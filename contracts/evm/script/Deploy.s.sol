// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {SamuraiToken} from "../src/SamuraiToken.sol";
import {SamuSwap} from "../src/SamuSwap.sol";

/// @dev Minimal cheatcode surface, so the script needs no forge-std checkout.
interface Vm {
    function envUint(string calldata name) external view returns (uint256);
    function envOr(string calldata name, uint256 defaultValue) external view returns (uint256);
    function startBroadcast() external;
    function stopBroadcast() external;
}

/// @title Deploy
/// @notice Deploys SamuraiToken and SamuSwap on any Subtensor EVM network.
/// @dev Nothing is hard-coded: the chain is chosen by the `--rpc-url` flag, the
///      expected chain ID and the swap settings come from the environment, and
///      the script refuses to broadcast on any other chain.
///
///      Required env:
///        TW_EXPECTED_CHAIN_ID   chain ID the operator expects (945 testnet,
///                               964 mainnet). Guard against a wrong RPC.
///      Optional env:
///        TW_SAMU_PER_TAO        swap rate (default 1e24 = 1,000,000 SAMU/TAO)
///        TW_SWAP_FUNDING_SAMU   whole SAMU moved into the swap at deploy time
///                               (default 0; fund later from the treasury)
///        TW_PROTOCOL_FEE_BPS    swap fee in basis points, 0 to 500
///                               (default 0 = fee off; 100 = 1%)
///
///      Run (never commit a key):
///        export TW_EXPECTED_CHAIN_ID=964
///        export TW_SAMU_PER_TAO=1000000000000000000000000
///        forge script script/Deploy.s.sol \
///          --rpc-url "$BITTENSOR_EVM_RPC_URL" \
///          --private-key "$DEPLOYER_PRIVATE_KEY" \
///          --broadcast
contract Deploy {
    Vm internal constant vm = Vm(0x7109709ECfa91a80626fF3989D68f67F5b1DD12D);

    event Deployed(address indexed samuToken, address indexed samuSwap, uint256 chainId, uint256 samuPerTao);
    event Funded(address indexed samuSwap, uint256 amount);
    event FeeConfigured(uint256 bps);

    function run() external returns (SamuraiToken token, SamuSwap swap) {
        uint256 expectedChainId = vm.envUint("TW_EXPECTED_CHAIN_ID");
        require(block.chainid == expectedChainId, "Deploy: chain ID mismatch - wrong RPC for the selected network");

        uint256 samuPerTao = vm.envOr("TW_SAMU_PER_TAO", uint256(1e24));
        require(samuPerTao > 0, "Deploy: zero rate");
        uint256 funding = vm.envOr("TW_SWAP_FUNDING_SAMU", uint256(0)) * 1e18;
        uint256 feeBps = vm.envOr("TW_PROTOCOL_FEE_BPS", uint256(0));

        vm.startBroadcast();
        token = new SamuraiToken();
        swap = new SamuSwap(address(token), samuPerTao);
        if (feeBps > 0) {
            swap.setFeeBps(feeBps);
            emit FeeConfigured(feeBps);
        }
        if (funding > 0) {
            require(token.transfer(address(swap), funding), "Deploy: funding transfer failed");
            emit Funded(address(swap), funding);
        }
        vm.stopBroadcast();

        emit Deployed(address(token), address(swap), block.chainid, samuPerTao);
    }
}
