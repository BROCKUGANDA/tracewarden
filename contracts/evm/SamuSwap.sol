// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

interface IERC20 {
    function balanceOf(address account) external view returns (uint256);
    function transfer(address to, uint256 amount) external returns (bool);
    function transferFrom(address from, address to, uint256 amount) external returns (bool);
}

/// @title SamuSwap
/// @notice Fixed-rate SAMU <-> native TAO swap for the SAMURAI subnet
///         (Bittensor testnet, netuid 693; Subtensor EVM chain ID 945).
/// @dev The treasury funds this contract with SAMU inventory; buyers pay
///      native TAO (the EVM gas token) and receive SAMU at `samuPerTao`
///      (whole SAMU per 1.0 native TAO, 18-decimal both sides). Sellers
///      return SAMU and receive native TAO at the same rate while the
///      contract holds a native balance. Owner can reprice and withdraw
///      accumulated native TAO. Testnet tokens have no monetary value.
contract SamuSwap {
    IERC20 public immutable samu;
    address public owner;
    address public pendingOwner;

    /// @dev SAMU wei paid out per 1 native wei paid in is derived as
    ///      samuPerTao * amount / 1e18; stored as whole SAMU per 1 TAO.
    uint256 public samuPerTao;

    event Buy(address indexed buyer, uint256 taoIn, uint256 samuOut);
    event Sell(address indexed seller, uint256 samuIn, uint256 taoOut);
    event RateUpdated(uint256 samuPerTao);
    event ProceedsWithdrawn(address indexed to, uint256 amount);
    event OwnershipTransferStarted(address indexed previousOwner, address indexed newOwner);

    error NotOwner();
    error ZeroAmount();
    error InsufficientInventory(uint256 available, uint256 requested);
    error InsufficientNative(uint256 available, uint256 requested);
    error TransferFailed();
    error ZeroAddress();
    error RateOutOfBounds();
    error DeadlinePassed();
    error InsufficientOutput(uint256 minimum, uint256 actual);

    modifier onlyOwner() {
        if (msg.sender != owner) revert NotOwner();
        _;
    }

    constructor(address samuToken, uint256 samuPerTao_) {
        if (samuToken == address(0)) revert ZeroAddress();
        if (samuPerTao_ == 0) revert ZeroAmount();
        samu = IERC20(samuToken);
        owner = msg.sender;
        samuPerTao = samuPerTao_;
        emit RateUpdated(samuPerTao_);
    }

    /// @notice Two-step ownership transfer, part 1: nominate a new owner.
    function transferOwnership(address newOwner) external onlyOwner {
        if (newOwner == address(0)) revert ZeroAddress();
        pendingOwner = newOwner;
        emit OwnershipTransferStarted(owner, newOwner);
    }

    /// @notice Two-step ownership transfer, part 2: nominee accepts.
    function acceptOwnership() external {
        if (msg.sender != pendingOwner) revert NotOwner();
        address previous = owner;
        owner = msg.sender;
        pendingOwner = address(0);
        emit OwnershipTransferred(previous, msg.sender);
    }

    event OwnershipTransferred(address indexed previousOwner, address indexed newOwner);

    /// @notice Reprice, bounded to +/-50% per call (front-run damping).
    function setRate(uint256 samuPerTao_) external onlyOwner {
        if (samuPerTao_ == 0) revert ZeroAmount();
        uint256 old = samuPerTao;
        if (samuPerTao_ * 2 < old || samuPerTao_ * 2 > old * 3) revert RateOutOfBounds();
        samuPerTao = samuPerTao_;
        emit RateUpdated(samuPerTao_);
    }

    /// @notice Buy SAMU with native TAO at the current rate.
    function buy() external payable {
        _buy(0, type(uint256).max);
    }

    /// @notice Buy with slippage + deadline protection.
    function buy(uint256 minSamuOut, uint256 deadline) external payable {
        _buy(minSamuOut, deadline);
    }

    function _buy(uint256 minSamuOut, uint256 deadline) internal {
        if (block.timestamp > deadline) revert DeadlinePassed();
        if (msg.value == 0) revert ZeroAmount();
        uint256 samuOut = (msg.value * samuPerTao) / 1e18;
        if (samuOut == 0) revert ZeroAmount();
        if (samuOut < minSamuOut) revert InsufficientOutput(minSamuOut, samuOut);
        uint256 available = samu.balanceOf(address(this));
        if (available < samuOut) revert InsufficientInventory(available, samuOut);
        if (!samu.transfer(msg.sender, samuOut)) revert TransferFailed();
        emit Buy(msg.sender, msg.value, samuOut);
    }

    /// @notice Sell SAMU back for native TAO at the current rate.
    function sell(uint256 samuAmount) external {
        _sell(samuAmount, 0, type(uint256).max);
    }

    /// @notice Sell with slippage + deadline protection.
    function sell(uint256 samuAmount, uint256 minTaoOut, uint256 deadline) external {
        _sell(samuAmount, minTaoOut, deadline);
    }

    function _sell(uint256 samuAmount, uint256 minTaoOut, uint256 deadline) internal {
        if (block.timestamp > deadline) revert DeadlinePassed();
        if (samuAmount == 0) revert ZeroAmount();
        uint256 taoOut = (samuAmount * 1e18) / samuPerTao;
        if (taoOut == 0) revert ZeroAmount();
        if (taoOut < minTaoOut) revert InsufficientOutput(minTaoOut, taoOut);
        if (address(this).balance < taoOut) {
            revert InsufficientNative(address(this).balance, taoOut);
        }
        if (!samu.transferFrom(msg.sender, address(this), samuAmount)) revert TransferFailed();
        (bool ok, ) = msg.sender.call{value: taoOut}("");
        if (!ok) revert TransferFailed();
        emit Sell(msg.sender, samuAmount, taoOut);
    }

    /// @dev Native still owed to future sellers if the whole SAMU
    ///      inventory were sold back at the current rate.
    function _sellObligation() internal view returns (uint256) {
        return (samu.balanceOf(address(this)) * 1e18) / samuPerTao;
    }

    /// @notice Excess native balance above sell obligations (withdrawable).
    function withdrawableExcess() public view returns (uint256) {
        uint256 bal = address(this).balance;
        uint256 owed = _sellObligation();
        return bal > owed ? bal - owed : 0;
    }

    /// @notice Withdraw only the excess above sell obligations.
    function withdrawProceeds(address to) external onlyOwner {
        _withdraw(to, withdrawableExcess());
    }

    /// @notice Withdraw an explicit amount, capped at the excess.
    function withdrawProceeds(address to, uint256 amount) external onlyOwner {
        uint256 excess = withdrawableExcess();
        if (amount > excess) revert InsufficientNative(excess, amount);
        _withdraw(to, amount);
    }

    function _withdraw(address to, uint256 amount) internal {
        if (to == address(0)) revert ZeroAddress();
        (bool ok, ) = to.call{value: amount}("");
        if (!ok) revert TransferFailed();
        emit ProceedsWithdrawn(to, amount);
    }

    receive() external payable {}
}
