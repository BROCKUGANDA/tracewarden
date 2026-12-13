// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {Ownable2Step} from "./Ownable2Step.sol";

/// @title TaoSubscriptions
/// @notice Recurring native-TAO subscriptions with escrow: subscribers
///         deposit TAO once; the merchant pulls one period price per elapsed
///         period; cancelling settles due periods and refunds the rest.
/// @dev Keeper-free pull model: claimFor(subscriber) is merchant-only and
///      pays periods elapsed since the last settlement (partial periods are
///      never charged). Subscribers fund their own escrow via subscribe().
///      Owner can reprice for future settlements; accrued periods always
///      settle at the price in force when claimed.
contract TaoSubscriptions is Ownable2Step {
    address public merchant;
    uint256 public pricePerPeriod;
    uint256 public periodSeconds;

    mapping(address => uint256) public escrow;
    mapping(address => uint256) public periodStart;
    mapping(address => bool) public active;

    event Subscribed(address indexed subscriber, uint256 amount);
    event Deposited(address indexed subscriber, uint256 amount, uint256 escrowBalance);
    event Claimed(address indexed subscriber, address indexed merchant, uint256 periods, uint256 amount);
    event Cancelled(address indexed subscriber, uint256 refunded);
    event MerchantUpdated(address indexed previousMerchant, address indexed newMerchant);
    event PricingUpdated(uint256 pricePerPeriod, uint256 periodSeconds);

    error ZeroAmount();
    error NotMerchant();
    error NotSubscriber();
    error NothingDue();
    error TransferFailed();

    constructor(address merchant_, uint256 pricePerPeriod_, uint256 periodSeconds_) {
        if (merchant_ == address(0)) revert ZeroAddress();
        if (pricePerPeriod_ == 0 || periodSeconds_ == 0) revert ZeroAmount();
        merchant = merchant_;
        pricePerPeriod = pricePerPeriod_;
        periodSeconds = periodSeconds_;
        emit MerchantUpdated(address(0), merchant_);
        emit PricingUpdated(pricePerPeriod_, periodSeconds_);
    }

    receive() external payable {
        _fund(msg.sender);
    }

    /// @notice Start (or top up) a subscription with native TAO.
    function subscribe() external payable {
        _fund(msg.sender);
    }

    /// @notice Fund another subscriber's escrow (gifted periods).
    function depositFor(address subscriber) external payable {
        if (subscriber == address(0)) revert ZeroAddress();
        _fund(subscriber);
    }

    modifier onlyMerchant() {
        if (msg.sender != merchant) revert NotMerchant();
        _;
    }

    /// @notice Merchant pulls all fully-elapsed periods for a subscriber.
    function claimFor(address subscriber) external onlyMerchant {
        uint256 due = _dueAmount(subscriber);
        if (due == 0) revert NothingDue();
        uint256 periodsPaid = due / pricePerPeriod;
        escrow[subscriber] -= due;
        periodStart[subscriber] += periodsPaid * periodSeconds;
        (bool ok,) = merchant.call{value: due}("");
        if (!ok) {
            escrow[subscriber] += due;
            periodStart[subscriber] -= periodsPaid * periodSeconds;
            revert TransferFailed();
        }
        emit Claimed(subscriber, merchant, periodsPaid, due);
    }

    /// @notice Subscriber cancels: due periods settle to the merchant,
    ///         the remaining escrow returns to the subscriber.
    function cancel() external {
        if (!active[msg.sender]) revert NotSubscriber();
        uint256 due = _dueAmount(msg.sender);
        uint256 refund = escrow[msg.sender] - due;
        active[msg.sender] = false;
        escrow[msg.sender] = 0;
        periodStart[msg.sender] = 0;
        if (due > 0) {
            (bool okMerchant,) = merchant.call{value: due}("");
            if (!okMerchant) revert TransferFailed();
        }
        if (refund > 0) {
            (bool ok,) = msg.sender.call{value: refund}("");
            if (!ok) revert TransferFailed();
        }
        emit Cancelled(msg.sender, refund);
    }

    function setMerchant(address newMerchant) external onlyOwner {
        if (newMerchant == address(0)) revert ZeroAddress();
        address previous = merchant;
        merchant = newMerchant;
        emit MerchantUpdated(previous, newMerchant);
    }

    function setPricing(uint256 pricePerPeriod_, uint256 periodSeconds_) external onlyOwner {
        if (pricePerPeriod_ == 0 || periodSeconds_ == 0) revert ZeroAmount();
        pricePerPeriod = pricePerPeriod_;
        periodSeconds = periodSeconds_;
        emit PricingUpdated(pricePerPeriod_, periodSeconds_);
    }

    /// @notice Amount currently claimable for a subscriber (whole periods).
    function dueAmount(address subscriber) external view returns (uint256) {
        return _dueAmount(subscriber);
    }

    function _fund(address subscriber) internal {
        if (msg.value == 0) revert ZeroAmount();
        if (!active[subscriber]) {
            active[subscriber] = true;
            periodStart[subscriber] = block.timestamp;
        }
        escrow[subscriber] += msg.value;
        emit Deposited(subscriber, msg.value, escrow[subscriber]);
        if (msg.sender == subscriber) emit Subscribed(subscriber, msg.value);
    }

    function _dueAmount(address subscriber) internal view returns (uint256) {
        if (!active[subscriber]) return 0;
        uint256 elapsed = block.timestamp - periodStart[subscriber];
        uint256 periods = elapsed / periodSeconds;
        uint256 due = periods * pricePerPeriod;
        uint256 held = escrow[subscriber];
        return due > held ? held : due;
    }
}
