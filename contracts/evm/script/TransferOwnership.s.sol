// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

interface IOwnable2Step {
    function owner() external view returns (address);
    function pendingOwner() external view returns (address);
    function transferOwnership(address newOwner) external;
    function acceptOwnership() external;
}

/// @dev Minimal cheatcode surface, so the script needs no forge-std checkout.
interface Vm {
    function envUint(string calldata name) external view returns (uint256);
    function envAddress(string calldata name) external view returns (address);
    function envOr(string calldata name, bool defaultValue) external view returns (bool);
    function startBroadcast() external;
    function stopBroadcast() external;
}

/// @title TransferOwnership
/// @notice Hands the token and swap contracts to a multisig (Safe) with the
///         two-step ownership pattern. Run it from the current owner key;
///         the multisig must then execute `acceptOwnership()` on each
///         contract before it becomes the owner.
/// @dev Nothing is hard-coded: addresses and the chain come from the
///      environment, and the script refuses to broadcast on another chain.
///
///      Required env:
///        TW_EXPECTED_CHAIN_ID  chain ID the operator expects (945 testnet,
///                              964 mainnet)
///        TW_SAMU_TOKEN         SamuraiToken address
///        TW_SAMU_SWAP          SamuSwap address
///        TW_MULTISIG           new owner (the Safe proxy address)
///      Optional env:
///        TW_ALLOW_EOA_OWNER    1 to allow a non-contract owner (hardware
///                              wallet). Default 0: the new owner must be a
///                              contract, so a typo cannot hand control to a
///                              random EOA.
///
///      Run (never commit a key):
///        export TW_EXPECTED_CHAIN_ID=964
///        forge script script/TransferOwnership.s.sol \
///          --rpc-url "$BITTENSOR_EVM_RPC_URL" \
///          --private-key "$DEPLOYER_PRIVATE_KEY" \
///          --broadcast
contract TransferOwnership {
    Vm internal constant vm = Vm(0x7109709ECfa91a80626fF3989D68f67F5b1DD12D);

    event OwnershipNominated(address indexed contractAddress, address indexed previousOwner, address indexed newOwner);

    function run() external {
        require(block.chainid == vm.envUint("TW_EXPECTED_CHAIN_ID"), "TransferOwnership: chain ID mismatch - wrong RPC");

        address token = vm.envAddress("TW_SAMU_TOKEN");
        address swap = vm.envAddress("TW_SAMU_SWAP");
        address newOwner = vm.envAddress("TW_MULTISIG");
        bool allowEoa = vm.envOr("TW_ALLOW_EOA_OWNER", false);

        require(token != address(0) && swap != address(0), "TransferOwnership: zero contract address");
        require(newOwner != address(0), "TransferOwnership: zero new owner");
        if (!allowEoa) {
            require(
                newOwner.code.length > 0,
                "TransferOwnership: new owner is not a contract (set TW_ALLOW_EOA_OWNER=1 to allow)"
            );
        }

        vm.startBroadcast();
        _nominate(token, newOwner);
        _nominate(swap, newOwner);
        vm.stopBroadcast();
    }

    function _nominate(address target, address newOwner) internal {
        IOwnable2Step ownable = IOwnable2Step(target);
        address currentOwner = ownable.owner();
        require(currentOwner == msg.sender, "TransferOwnership: broadcaster is not the current owner");
        address pending = ownable.pendingOwner();
        require(pending == address(0) || pending == newOwner, "TransferOwnership: a different transfer is pending");
        ownable.transferOwnership(newOwner);
        emit OwnershipNominated(target, currentOwner, newOwner);
    }
}
