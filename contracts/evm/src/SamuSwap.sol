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
///
///      Fee: the owner can switch on a protocol fee in basis points
///      (0 to 500 = 0% to 5%, 0 by default). The fee does not change the
///      rate: the rate formula is the same, and the fee is taken from the
///      amount in. The fee stays in this contract as native TAO, is counted
///      in `accruedFees`, and can be sent to `feeRecipient` with
///      `withdrawFees`. Every fee is recorded in an event, so a reviewer can
///      add up the whole history on chain.
///
///      Accounting: the native balance has exactly two claims on it.
///      1. `sellerBacking()`: the reserve that pays every seller if all SAMU
///         in inventory comes back at the current rate. It is gross of the
///         fee, so setting the fee to 0 later cannot leave a seller unpaid.
///      2. `accruedFees`: the protocol fee not yet paid out.
///      Owner proceeds are only what is above both. So a fee is counted
///      once, either as owner proceeds or as a fee, never as both, and
///      `sellerBacking()` is always kept whole.
///      Invariant: after any owner withdrawal, balance >= sellerBacking().
contract SamuSwap {
    IERC20 public immutable samu;
    address public owner;
    address public pendingOwner;

    /// @dev SAMU wei paid out per 1 native wei paid in is derived as
    ///      samuPerTao * amount / 1e18; stored as whole SAMU per 1 TAO.
    uint256 public samuPerTao;

    /// @dev Hard cap on the fee. 500 bps = 5%. A cap bounds the cost to a
    ///      user even if the owner key is lost or misused.
    uint256 public constant MAX_FEE_BPS = 500;
    uint256 public constant BPS_DENOMINATOR = 10_000;

    /// @notice Protocol fee in basis points. 0 means the fee is off.
    uint256 public protocolFeeBps;

    /// @notice Address that can collect the accrued protocol fee.
    address public feeRecipient;

    /// @notice Native TAO held here as protocol fee, not yet withdrawn.
    uint256 public accruedFees;

    event Buy(address indexed buyer, uint256 taoIn, uint256 samuOut);
    event Sell(address indexed seller, uint256 samuIn, uint256 taoOut);
    event RateUpdated(uint256 samuPerTao);
    event ProceedsWithdrawn(address indexed to, uint256 amount);
    event OwnershipTransferStarted(address indexed previousOwner, address indexed newOwner);
    event FeeUpdated(uint256 previousBps, uint256 newBps);
    event FeeRecipientUpdated(address indexed previousRecipient, address indexed newRecipient);
    event FeeAccrued(address indexed payer, uint256 amount);
    event FeesWithdrawn(address indexed to, uint256 amount);

    error NotOwner();
    error ZeroAmount();
    error InsufficientInventory(uint256 available, uint256 requested);
    error InsufficientNative(uint256 available, uint256 requested);
    error TransferFailed();
    error ZeroAddress();
    error RateOutOfBounds();
    error DeadlinePassed();
    error InsufficientOutput(uint256 minimum, uint256 actual);
    error FeeTooHigh(uint256 bps, uint256 maxBps);

    modifier onlyOwner() {
        if (msg.sender != owner) revert NotOwner();
        _;
    }

    constructor(address samuToken, uint256 samuPerTao_) {
        if (samuToken == address(0)) revert ZeroAddress();
        if (samuPerTao_ == 0) revert ZeroAmount();
        samu = IERC20(samuToken);
        owner = msg.sender;
        feeRecipient = msg.sender;
        samuPerTao = samuPerTao_;
        emit RateUpdated(samuPerTao_);
        emit FeeRecipientUpdated(address(0), msg.sender);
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

    /// @notice Switch the protocol fee on or off. 0 turns it off.
    /// @dev Bounded by MAX_FEE_BPS so the fee can never pass 5%.
    function setFeeBps(uint256 bps) external onlyOwner {
        if (bps > MAX_FEE_BPS) revert FeeTooHigh(bps, MAX_FEE_BPS);
        uint256 previous = protocolFeeBps;
        protocolFeeBps = bps;
        emit FeeUpdated(previous, bps);
    }

    /// @notice Set the address that collects the fee.
    function setFeeRecipient(address newRecipient) external onlyOwner {
        if (newRecipient == address(0)) revert ZeroAddress();
        address previous = feeRecipient;
        feeRecipient = newRecipient;
        emit FeeRecipientUpdated(previous, newRecipient);
    }

    /// @notice Send the accrued fee to `feeRecipient`.
    /// @dev Capped at the native TAO above the seller reserve, so the fee can
    ///      never take the money that backs a sell. The fee is paid once:
    ///      `withdrawableExcess` leaves it out of owner proceeds.
    function withdrawFees() external onlyOwner {
        uint256 amount = feeWithdrawable();
        if (amount == 0) revert ZeroAmount();
        accruedFees -= amount;
        emit FeesWithdrawn(feeRecipient, amount);
        _withdraw(feeRecipient, amount);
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
        uint256 fee = (msg.value * protocolFeeBps) / BPS_DENOMINATOR;
        uint256 netIn = msg.value - fee;
        // Same rate formula on the net amount: the fee does not move the rate.
        uint256 samuOut = (netIn * samuPerTao) / 1e18;
        if (samuOut == 0) revert ZeroAmount();
        if (samuOut < minSamuOut) revert InsufficientOutput(minSamuOut, samuOut);
        uint256 available = samu.balanceOf(address(this));
        if (available < samuOut) revert InsufficientInventory(available, samuOut);
        if (!samu.transfer(msg.sender, samuOut)) revert TransferFailed();
        if (fee > 0) {
            accruedFees += fee;
            emit FeeAccrued(msg.sender, fee);
        }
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
        // Same rate formula: the fee does not move the rate.
        uint256 taoOut = (samuAmount * 1e18) / samuPerTao;
        if (taoOut == 0) revert ZeroAmount();
        uint256 fee = (taoOut * protocolFeeBps) / BPS_DENOMINATOR;
        uint256 payout = taoOut - fee;
        // minTaoOut applies to what the seller really receives.
        if (payout < minTaoOut) revert InsufficientOutput(minTaoOut, payout);
        if (address(this).balance < taoOut) {
            revert InsufficientNative(address(this).balance, taoOut);
        }
        if (!samu.transferFrom(msg.sender, address(this), samuAmount)) revert TransferFailed();
        if (fee > 0) {
            accruedFees += fee;
            emit FeeAccrued(msg.sender, fee);
        }
        (bool ok,) = msg.sender.call{value: payout}("");
        if (!ok) revert TransferFailed();
        emit Sell(msg.sender, samuAmount, payout);
    }

    /// @notice Native TAO this contract keeps to pay sellers if all SAMU in
    ///         inventory comes back at the current rate, before any fee.
    /// @dev Reserve is gross of the fee on purpose: the fee can be set to 0
    ///      at any time, and then a seller gets the full rate. So only the
    ///      gross number is provably safe to reserve.
    function sellerBacking() public view returns (uint256) {
        return (samu.balanceOf(address(this)) * 1e18) / samuPerTao;
    }

    /// @notice Part of `accruedFees` the balance can cover today.
    function feeWithdrawable() public view returns (uint256) {
        uint256 bal = address(this).balance;
        uint256 backing = sellerBacking();
        uint256 spare = bal > backing ? bal - backing : 0;
        return accruedFees < spare ? accruedFees : spare;
    }

    /// @notice Owner proceeds: native above seller reserve and above fees.
    /// @dev The fee is subtracted here, so `withdrawProceeds` can never take
    ///      money that `accruedFees` also reports. One fee, one claim.
    function withdrawableExcess() public view returns (uint256) {
        uint256 bal = address(this).balance;
        uint256 claims = sellerBacking() + accruedFees;
        return bal > claims ? bal - claims : 0;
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
        (bool ok,) = to.call{value: amount}("");
        if (!ok) revert TransferFailed();
        emit ProceedsWithdrawn(to, amount);
    }

    receive() external payable {}
}
