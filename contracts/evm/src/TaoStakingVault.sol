// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {IStakingV2} from "./precompiles/PrecompileInterfaces.sol";
import {Ownable2Step} from "./Ownable2Step.sol";

/// @title TaoStakingVault
/// @notice Owner-operated wrapper around the Bittensor staking-v2 precompile
///         (0x0000000000000000000000000000000000000805).
/// @dev The vault's own ss58 mirror is the staking coldkey: stake added here
///      is staked by this contract, so only the owner moves it. Amounts on
///      the precompile are rao (1 TAO = 1e9 rao); this wrapper takes wei
///      (1e18 units) and converts (raodiv = wei / 1e9). Sub-1e9-wei dust from
///      a stake call stays in the vault (sweep via withdrawTao).
///      Unstaked TAO returns to this contract's native balance.
contract TaoStakingVault is Ownable2Step {
    /// @notice Native units per rao (1e18 wei per TAO, 1e9 rao per TAO).
    uint256 public constant WEI_PER_RAO = 1e9;

    IStakingV2 public immutable stakingV2;

    event Staked(bytes32 indexed hotkey, uint256 indexed netuid, uint256 weiAmount, uint256 raoAmount);
    event Unstaked(bytes32 indexed hotkey, uint256 indexed netuid, uint256 alphaAmount);
    event StakeMoved(
        bytes32 indexed originHotkey,
        bytes32 indexed destinationHotkey,
        uint256 indexed originNetuid,
        uint256 destinationNetuid,
        uint256 alphaAmount
    );
    event StakeTransferred(
        bytes32 indexed destinationColdkey,
        bytes32 indexed hotkey,
        uint256 indexed originNetuid,
        uint256 destinationNetuid,
        uint256 alphaAmount
    );
    event TaoWithdrawn(address indexed to, uint256 amount);

    error ZeroAmount();
    error DustAmount();
    error TransferFailed();

    constructor(address stakingV2_) {
        if (stakingV2_ == address(0)) revert ZeroAddress();
        stakingV2 = IStakingV2(stakingV2_);
    }

    receive() external payable {}

    /// @notice Stake native TAO sent with the call to (hotkey, netuid).
    function stake(bytes32 hotkey, uint256 netuid) external payable onlyOwner {
        uint256 rao = msg.value / WEI_PER_RAO;
        if (rao == 0) revert DustAmount();
        stakingV2.addStake{value: rao * WEI_PER_RAO}(hotkey, rao, netuid);
        emit Staked(hotkey, netuid, msg.value, rao);
    }

    /// @notice Remove stake; the TAO returns to this vault's balance.
    /// @dev Amount is ALPHA-denominated (1 alpha = 1e9 alpha-units), matching
    ///      the precompile: addStake takes TAO rao, remove/move/transfer take
    ///      alpha amounts. Read stakeOf() for the current alpha balance.
    function unstake(bytes32 hotkey, uint256 netuid, uint256 alphaAmount) external onlyOwner {
        if (alphaAmount == 0) revert ZeroAmount();
        stakingV2.removeStake{value: 0}(hotkey, alphaAmount, netuid);
        emit Unstaked(hotkey, netuid, alphaAmount);
    }

    /// @notice Move stake between hotkeys/subnets (same coldkey: this vault).
    function moveStake(
        bytes32 originHotkey,
        bytes32 destinationHotkey,
        uint256 originNetuid,
        uint256 destinationNetuid,
        uint256 alphaAmount
    ) external onlyOwner {
        if (alphaAmount == 0) revert ZeroAmount();
        stakingV2.moveStake{value: 0}(originHotkey, destinationHotkey, originNetuid, destinationNetuid, alphaAmount);
        emit StakeMoved(originHotkey, destinationHotkey, originNetuid, destinationNetuid, alphaAmount);
    }

    /// @notice Transfer stake to another coldkey (alpha amount).
    function transferStake(
        bytes32 destinationColdkey,
        bytes32 hotkey,
        uint256 originNetuid,
        uint256 destinationNetuid,
        uint256 alphaAmount
    ) external onlyOwner {
        if (alphaAmount == 0) revert ZeroAmount();
        stakingV2.transferStake{value: 0}(destinationColdkey, hotkey, originNetuid, destinationNetuid, alphaAmount);
        emit StakeTransferred(destinationColdkey, hotkey, originNetuid, destinationNetuid, alphaAmount);
    }

    /// @notice Sweep free native TAO (unstake proceeds, dust) to an address.
    function withdrawTao(address to, uint256 amount) external onlyOwner {
        if (to == address(0)) revert ZeroAddress();
        if (amount == 0) revert ZeroAmount();
        (bool ok,) = to.call{value: amount}("");
        if (!ok) revert TransferFailed();
        emit TaoWithdrawn(to, amount);
    }

    function stakeOf(bytes32 hotkey, bytes32 coldkey, uint256 netuid) external view returns (uint256) {
        return stakingV2.getStake(hotkey, coldkey, netuid);
    }

    function totalStakeOnSubnet(bytes32 coldkey, uint256 netuid) external view returns (uint256) {
        return stakingV2.getTotalColdkeyStakeOnSubnet(coldkey, netuid);
    }
}
