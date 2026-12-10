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

    /// @dev SAMU wei paid out per 1 native wei paid in is derived as
    ///      samuPerTao * amount / 1e18; stored as whole SAMU per 1 TAO.
    uint256 public samuPerTao;

    event Buy(address indexed buyer, uint256 taoIn, uint256 samuOut);
    event Sell(address indexed seller, uint256 samuIn, uint256 taoOut);
    event RateUpdated(uint256 samuPerTao);
    event ProceedsWithdrawn(address indexed to, uint256 amount);

    error NotOwner();
    error ZeroAmount();
    error InsufficientInventory(uint256 available, uint256 requested);
    error InsufficientNative(uint256 available, uint256 requested);
    error TransferFailed();

    modifier onlyOwner() {
        if (msg.sender != owner) revert NotOwner();
        _;
    }

    constructor(address samuToken, uint256 samuPerTao_) {
        samu = IERC20(samuToken);
        owner = msg.sender;
        samuPerTao = samuPerTao_;
        emit RateUpdated(samuPerTao_);
    }

    function setRate(uint256 samuPerTao_) external onlyOwner {
        samuPerTao = samuPerTao_;
        emit RateUpdated(samuPerTao_);
    }

    /// @notice Buy SAMU with native TAO at the current rate.
    function buy() external payable {
        if (msg.value == 0) revert ZeroAmount();
        uint256 samuOut = (msg.value * samuPerTao) / 1e18;
        if (samuOut == 0) revert ZeroAmount();
        uint256 available = samu.balanceOf(address(this));
        if (available < samuOut) revert InsufficientInventory(available, samuOut);
        if (!samu.transfer(msg.sender, samuOut)) revert TransferFailed();
        emit Buy(msg.sender, msg.value, samuOut);
    }

    /// @notice Sell SAMU back for native TAO at the current rate.
    function sell(uint256 samuAmount) external {
        if (samuAmount == 0) revert ZeroAmount();
        uint256 taoOut = (samuAmount * 1e18) / samuPerTao;
        if (taoOut == 0) revert ZeroAmount();
        if (address(this).balance < taoOut) {
            revert InsufficientNative(address(this).balance, taoOut);
        }
        if (!samu.transferFrom(msg.sender, address(this), samuAmount)) revert TransferFailed();
        (bool ok, ) = msg.sender.call{value: taoOut}("");
        if (!ok) revert TransferFailed();
        emit Sell(msg.sender, samuAmount, taoOut);
    }

    /// @notice Withdraw accumulated native TAO proceeds to the owner.
    function withdrawProceeds(address to) external onlyOwner {
        uint256 amount = address(this).balance;
        (bool ok, ) = to.call{value: amount}("");
        if (!ok) revert TransferFailed();
        emit ProceedsWithdrawn(to, amount);
    }

    receive() external payable {}
}
