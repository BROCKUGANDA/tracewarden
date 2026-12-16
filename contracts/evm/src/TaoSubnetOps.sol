// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {ISubnet, INeuron, ICrowdloan} from "./precompiles/PrecompileInterfaces.sol";
import {Ownable2Step} from "./Ownable2Step.sol";

/// @title TaoSubnetOps
/// @notice Owner-operated wrapper for subnet lifecycle transactions via the
///         subnet (0x803), neuron (0x804), and crowdloan (0x809) precompiles:
///         subnet registration, burned miner registration, weight setting,
///         and crowdloans (the crowd-funded subnet-registration lock path).
/// @dev Acts as this contract's ss58 mirror coldkey. Registration amounts
///      ride msg.value (subnet/neuron registration is payable; the lock or
///      burn cost is chain-determined). Crowdloan amounts are uint64 rao
///      (1 TAO = 1e9 rao) converted here from the wei value sent.
///      All mutators are owner-only: the contract identity IS the actor.
contract TaoSubnetOps is Ownable2Step {
    uint256 public constant WEI_PER_RAO = 1e9;

    ISubnet public immutable subnet;
    INeuron public immutable neuron;
    ICrowdloan public immutable crowdloan;

    event SubnetRegistered(bytes32 indexed hotkey, uint256 weiSent);
    event BurnedRegistered(uint16 indexed netuid, bytes32 indexed hotkey, uint256 weiSent);
    event WeightsSet(uint16 indexed netuid, uint256 destCount);
    event WeightsCommitted(uint16 indexed netuid, bytes32 indexed commitHash);
    event WeightsRevealed(uint16 indexed netuid, uint256 uidCount);
    event CrowdloanCreated(uint64 indexed depositRao, address indexed targetAddress, uint256 weiSent);
    event CrowdloanContributed(uint32 indexed crowdloanId, uint256 weiAmount, uint64 raoAmount);
    event CrowdloanSettled(uint32 indexed crowdloanId, address indexed operation);

    error ZeroAmount();
    error DustAmount();

    constructor(address subnet_, address neuron_, address crowdloan_) {
        if (subnet_ == address(0) || neuron_ == address(0) || crowdloan_ == address(0)) revert ZeroAddress();
        subnet = ISubnet(subnet_);
        neuron = INeuron(neuron_);
        crowdloan = ICrowdloan(crowdloan_);
    }

    receive() external payable {}

    /// @notice Register a subnet (hardened dynamic lock rides msg.value).
    function registerSubnet(bytes32 hotkey) external payable onlyOwner {
        if (msg.value == 0) revert ZeroAmount();
        subnet.registerNetwork{value: msg.value}(hotkey);
        emit SubnetRegistered(hotkey, msg.value);
    }

    /// @notice Register a subnet with full identity metadata (rides msg.value).
    function registerSubnetWithIdentity(
        bytes32 hotkey,
        string calldata subnetName,
        string calldata githubRepo,
        string calldata subnetContact,
        string calldata subnetUrl,
        string calldata discord,
        string calldata description,
        string calldata logoUrl,
        string calldata additional
    ) external payable onlyOwner {
        if (msg.value == 0) revert ZeroAmount();
        subnet.registerNetwork{value: msg.value}(
            hotkey, subnetName, githubRepo, subnetContact, subnetUrl, discord, description, logoUrl, additional
        );
        emit SubnetRegistered(hotkey, msg.value);
    }

    /// @notice Burned (paid) miner/validator registration; cost rides msg.value.
    function burnedRegister(uint16 netuid, bytes32 hotkey) external payable onlyOwner {
        if (msg.value == 0) revert ZeroAmount();
        neuron.burnedRegister{value: msg.value}(netuid, hotkey);
        emit BurnedRegistered(netuid, hotkey, msg.value);
    }

    /// @notice Direct weight setting by this contract's coldkey identity.
    function setWeights(uint16 netuid, uint16[] calldata dests, uint16[] calldata weights, uint64 versionKey)
        external
        onlyOwner
    {
        neuron.setWeights{value: 0}(netuid, dests, weights, versionKey);
        emit WeightsSet(netuid, dests.length);
    }

    /// @notice Commit-reveal weights, step 1: commit the hash.
    function commitWeights(uint16 netuid, bytes32 commitHash) external onlyOwner {
        neuron.commitWeights{value: 0}(netuid, commitHash);
        emit WeightsCommitted(netuid, commitHash);
    }

    /// @notice Commit-reveal weights, step 2: reveal uids/values/salt.
    function revealWeights(
        uint16 netuid,
        uint16[] calldata uids,
        uint16[] calldata values,
        uint16[] calldata salt,
        uint64 versionKey
    ) external onlyOwner {
        neuron.revealWeights{value: 0}(netuid, uids, values, salt, versionKey);
        emit WeightsRevealed(netuid, uids.length);
    }

    /// @notice Create a crowdloan toward a subnet registration lock (rao amounts ride params, wei msg.value).
    function createCrowdloan(
        uint64 depositRao,
        uint64 minContributionRao,
        uint64 capRao,
        uint32 endBlock,
        address targetAddress
    ) external payable onlyOwner {
        crowdloan.create{value: msg.value}(depositRao, minContributionRao, capRao, endBlock, targetAddress);
        emit CrowdloanCreated(depositRao, targetAddress, msg.value);
    }

    /// @notice Contribute wei value to a crowdloan (converted to rao).
    function contributeCrowdloan(uint32 crowdloanId) external payable onlyOwner {
        uint64 rao = uint64(msg.value / WEI_PER_RAO);
        if (rao == 0) revert DustAmount();
        crowdloan.contribute{value: msg.value}(crowdloanId, rao);
        emit CrowdloanContributed(crowdloanId, msg.value, rao);
    }

    function finalizeCrowdloan(uint32 crowdloanId) external onlyOwner {
        crowdloan.finalize{value: 0}(crowdloanId);
        emit CrowdloanSettled(crowdloanId, msg.sender);
    }

    function refundCrowdloan(uint32 crowdloanId) external onlyOwner {
        crowdloan.refund{value: 0}(crowdloanId);
        emit CrowdloanSettled(crowdloanId, msg.sender);
    }

    function withdrawCrowdloan(uint32 crowdloanId) external onlyOwner {
        crowdloan.withdraw{value: 0}(crowdloanId);
        emit CrowdloanSettled(crowdloanId, msg.sender);
    }

    /// @notice uid of a hotkey on a subnet (false + zero when unregistered); reverts via precompile if substrate rejects.
    function uidOf(uint16 netuid, bytes32 hotkey) external view returns (bool, uint16) {
        return neuron.getUid(netuid, hotkey);
    }
}
