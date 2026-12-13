// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

interface IERC20 {
    function balanceOf(address account) external view returns (uint256);
    function approve(address spender, uint256 amount) external returns (bool);
    function transfer(address to, uint256 amount) external returns (bool);
}

interface IWrappedNative {
    function deposit() external payable;
}

/// @dev Uniswap V2 surface. Hotkeyswap V2 and other V2 forks use it.
interface IV2Router {
    function factory() external view returns (address);
    function addLiquidity(
        address tokenA,
        address tokenB,
        uint256 amountADesired,
        uint256 amountBDesired,
        uint256 amountAMin,
        uint256 amountBMin,
        address to,
        uint256 deadline
    ) external returns (uint256 amountA, uint256 amountB, uint256 liquidity);
}

interface IV2Factory {
    function getPair(address tokenA, address tokenB) external view returns (address);
}

/// @dev Minimal cheatcode surface, so the script needs no forge-std checkout.
interface Vm {
    function envUint(string calldata name) external view returns (uint256);
    function envAddress(string calldata name) external view returns (address);
    function envOr(string calldata name, uint256 defaultValue) external view returns (uint256);
    function startBroadcast() external;
    function stopBroadcast() external;
}

/// @title AddLiquidity
/// @notice Creates or tops up a SAMU/WTAO pool on a Uniswap V2 style DEX,
///         so SAMU can be bought and sold at a market price instead of only
///         at the fixed `SamuSwap` rate.
/// @dev Nothing is hard-coded: the chain, the DEX, the wrapped-native token
///      and the SAMU address all come from the environment, and the script
///      refuses to broadcast on any other chain.
///
///      Required env:
///        TW_EXPECTED_CHAIN_ID   964 mainnet, 945 testnet, 31337 local
///        TW_ROUTER              V2 router address on that chain
///        TW_FACTORY             V2 factory address on that chain
///        TW_WTAO                wrapped native TAO address on that chain
///        TW_SAMU                deployed SamuraiToken address
///        TW_LIQUIDITY_SAMU      whole SAMU to put in the pool
///        TW_LIQUIDITY_WTAO_WEI  WTAO (wei) to put in the pool
///      Optional env:
///        TW_WRAP_TAO_WEI        native TAO to wrap into WTAO first (default 0)
///        TW_SLIPPAGE_BPS        min-out tolerance, 0 to 5000 (default 50 = 0.5%)
///        TW_DEADLINE_SECONDS    how long the transaction may wait (default 600)
///
///      Run (never commit a key):
///        export TW_EXPECTED_CHAIN_ID=964
///        export TW_ROUTER=0x...
///        forge script script/AddLiquidity.s.sol \
///          --rpc-url "$BITTENSOR_EVM_RPC_URL" \
///          --private-key "$DEPLOYER_PRIVATE_KEY" \
///          --broadcast
///
///      This moves real funds. Read the size of both amounts twice. A pool
///      sets a public price; if the first trade is small, the price is easy
///      to move. Start small.
contract AddLiquidity {
    Vm internal constant vm = Vm(0x7109709ECfa91a80626fF3989D68f67F5b1DD12D);

    uint256 internal constant MAX_SLIPPAGE_BPS = 5_000;
    uint256 internal constant BPS_DENOMINATOR = 10_000;

    event PoolReady(address indexed pair, address indexed wtao, address indexed samu);
    event LiquidityAdded(address indexed pair, uint256 wtaoAmount, uint256 samuAmount, uint256 liquidity);

    error WrongChain(uint256 expected, uint256 actual);
    error MissingContract(string name, address target);
    error BadConfig(string reason);
    error NotEnoughBalance(address token, uint256 have, uint256 want);
    error ApprovalFailed(address token);

    function run() external {
        uint256 expectedChainId = vm.envUint("TW_EXPECTED_CHAIN_ID");
        if (block.chainid != expectedChainId) {
            revert WrongChain(expectedChainId, block.chainid);
        }

        address router = vm.envAddress("TW_ROUTER");
        address factory = vm.envAddress("TW_FACTORY");
        address wtao = vm.envAddress("TW_WTAO");
        address samu = vm.envAddress("TW_SAMU");

        _requireContract("TW_ROUTER", router);
        _requireContract("TW_FACTORY", factory);
        _requireContract("TW_WTAO", wtao);
        _requireContract("TW_SAMU", samu);

        if (samu == wtao) revert BadConfig("TW_SAMU equals TW_WTAO");
        if (IV2Router(router).factory() != factory) {
            revert BadConfig("TW_FACTORY is not the router's factory");
        }

        uint256 samuWanted = vm.envUint("TW_LIQUIDITY_SAMU") * 1e18;
        uint256 wtaoWanted = vm.envUint("TW_LIQUIDITY_WTAO_WEI");
        if (samuWanted == 0 || wtaoWanted == 0) {
            revert BadConfig("both liquidity amounts must be greater than zero");
        }

        uint256 slippageBps = vm.envOr("TW_SLIPPAGE_BPS", uint256(50));
        if (slippageBps > MAX_SLIPPAGE_BPS) {
            revert BadConfig("TW_SLIPPAGE_BPS above 5000 (50%)");
        }
        uint256 deadline = block.timestamp + vm.envOr("TW_DEADLINE_SECONDS", uint256(600));

        uint256 wrapTao = vm.envOr("TW_WRAP_TAO_WEI", uint256(0));
        if (wrapTao > 0 && msg.sender.balance < wrapTao) {
            revert NotEnoughBalance(address(0), msg.sender.balance, wrapTao);
        }

        // The wrap happens on chain, so count it in before the balance check.
        _requireBalance(wtao, IERC20(wtao).balanceOf(msg.sender) + wrapTao, wtaoWanted);
        _requireBalance(samu, samuWanted);

        // Zero means the pool does not exist yet; the router will create it.
        emit PoolReady(IV2Factory(factory).getPair(wtao, samu), wtao, samu);

        vm.startBroadcast();
        if (wrapTao > 0) {
            IWrappedNative(wtao).deposit{value: wrapTao}();
        }
        _approve(wtao, router, wtaoWanted);
        _approve(samu, router, samuWanted);
        (uint256 usedWtao, uint256 usedSamu, uint256 liquidity) = IV2Router(router)
            .addLiquidity(
                wtao,
                samu,
                wtaoWanted,
                samuWanted,
                _minOut(wtaoWanted, slippageBps),
                _minOut(samuWanted, slippageBps),
                msg.sender,
                deadline
            );
        vm.stopBroadcast();

        emit LiquidityAdded(IV2Factory(factory).getPair(wtao, samu), usedWtao, usedSamu, liquidity);
    }

    function _minOut(uint256 amount, uint256 slippageBps) internal pure returns (uint256) {
        return (amount * (BPS_DENOMINATOR - slippageBps)) / BPS_DENOMINATOR;
    }

    function _approve(address token, address spender, uint256 amount) internal {
        if (!IERC20(token).approve(spender, amount)) revert ApprovalFailed(token);
    }

    function _requireBalance(address token, uint256 want) internal view {
        _requireBalance(token, IERC20(token).balanceOf(msg.sender), want);
    }

    function _requireBalance(address token, uint256 have, uint256 want) internal pure {
        if (have < want) revert NotEnoughBalance(token, have, want);
    }

    function _requireContract(string memory name, address target) internal view {
        if (target.code.length == 0) revert MissingContract(name, target);
    }

    receive() external payable {}
}
