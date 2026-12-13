// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {WrappedTAO} from "../src/WrappedTAO.sol";
import {TaoStakingVault} from "../src/TaoStakingVault.sol";
import {TaoBridge} from "../src/TaoBridge.sol";
import {TaoSubnetOps} from "../src/TaoSubnetOps.sol";
import {SamuVesting} from "../src/SamuVesting.sol";
import {SamuAirdrop} from "../src/SamuAirdrop.sol";
import {TaoSubscriptions} from "../src/TaoSubscriptions.sol";

interface Vm {
    function deal(address account, uint256 newBalance) external;
    function prank(address msgSender) external;
    function warp(uint256 newTimestamp) external;
    function expectRevert() external;
    function etch(address targetAddress, bytes calldata newRuntimeBytecode) external;
}

contract MockERC20 {
    mapping(address => uint256) public balanceOf;
    uint256 public totalSupply;

    constructor(uint256 supply) {
        balanceOf[msg.sender] = supply;
        totalSupply = supply;
    }

    function transfer(address to, uint256 amount) external returns (bool) {
        balanceOf[msg.sender] -= amount;
        balanceOf[to] += amount;
        return true;
    }
}

contract MockStakingV2 {
    bytes32 public lastHotkey;
    uint256 public lastAmount;
    uint256 public lastNetuid;
    uint256 public lastValue;
    uint256 public removeCalls;

    function addStake(bytes32 hotkey, uint256 amount, uint256 netuid) external payable {
        lastHotkey = hotkey;
        lastAmount = amount;
        lastNetuid = netuid;
        lastValue = msg.value;
    }

    function removeStake(bytes32 hotkey, uint256 amount, uint256 netuid) external payable {
        lastHotkey = hotkey;
        lastAmount = amount;
        lastNetuid = netuid;
        removeCalls += 1;
    }

    function moveStake(bytes32, bytes32, uint256, uint256, uint256) external payable {}

    function transferStake(bytes32, bytes32, uint256, uint256, uint256) external payable {}

    function getStake(bytes32, bytes32, uint256) external pure returns (uint256) {
        return 777;
    }

    function getTotalColdkeyStakeOnSubnet(bytes32, uint256) external pure returns (uint256) {
        return 888;
    }
}

contract MockBalanceTransfer {
    bytes32 public lastDestination;
    bool public lastKeepAlive;
    uint256 public lastValue;
    uint256 public lastAmount;

    function transferAll(bytes32 destination, bool keepAlive) external payable {
        lastDestination = destination;
        lastKeepAlive = keepAlive;
        lastValue = msg.value;
    }

    function transferKeepAlive(bytes32 destination, uint256 amount) external payable {
        lastDestination = destination;
        lastAmount = amount;
        lastValue = msg.value;
    }

    function transfer(bytes32) external payable {}
}

contract MockBalance {
    function getFreeBalance(bytes32) external pure returns (uint256) {
        return 4242;
    }
}

contract MockSubnet {
    bytes32 public lastHotkey;
    uint256 public lastValue;

    function registerNetwork(bytes32 hotkey) external payable {
        lastHotkey = hotkey;
        lastValue = msg.value;
    }
}

contract MockNeuron {
    uint16 public lastNetuid;
    bytes32 public lastHotkey;
    uint256 public lastValue;
    uint256 public weightsCount;

    function burnedRegister(uint16 netuid, bytes32 hotkey) external payable {
        lastNetuid = netuid;
        lastHotkey = hotkey;
        lastValue = msg.value;
    }

    function setWeights(uint16, uint16[] calldata dests, uint16[] calldata, uint64) external payable {
        weightsCount = dests.length;
    }

    function commitWeights(uint16, bytes32) external payable {}

    function revealWeights(uint16, uint16[] calldata, uint16[] calldata, uint16[] calldata, uint64)
        external
        payable
    {}

    function getUid(uint16, bytes32) external pure returns (bool, uint16) {
        return (true, 7);
    }
}

contract MockCrowdloan {
    uint32 public lastId;
    uint64 public lastAmount;

    function contribute(uint32 crowdloanId, uint64 amount) external payable {
        lastId = crowdloanId;
        lastAmount = amount;
    }

    function create(uint64, uint64, uint64, uint32, address) external payable {}

    function finalize(uint32) external payable {}

    function refund(uint32) external payable {}

    function withdraw(uint32) external payable {}
}

contract TaoContractsTest {
    Vm constant vm = Vm(address(0x7109709ECfa91a80626fF3989D68f67F5b1DD12D));

    address constant ALICE = address(0xA11CE);
    address constant BOB = address(0xB0B);
    address constant MERCHANT = address(0xC001);

    function assertEq(uint256 a, uint256 b) internal pure {
        if (a != b) revert("assertEq(uint) failed");
    }

    function assertEq(address a, address b) internal pure {
        if (a != b) revert("assertEq(address) failed");
    }

    function assertTrue(bool x) internal pure {
        if (!x) revert("assertTrue failed");
    }

    function testWrappedTao() public {
        WrappedTAO wtao = new WrappedTAO();
        assertEq(wtao.totalSupply(), 0);
        vm.deal(ALICE, 5 ether);
        vm.prank(ALICE);
        wtao.deposit{value: 2 ether}();
        assertEq(wtao.balanceOf(ALICE), 2 ether);
        assertEq(wtao.totalSupply(), 2 ether);
        vm.prank(ALICE);
        wtao.withdraw(1 ether);
        assertEq(wtao.balanceOf(ALICE), 1 ether);
        vm.prank(ALICE);
        assertTrue(wtao.transfer(BOB, 0.4 ether));
        vm.prank(ALICE);
        assertTrue(wtao.approve(BOB, 0.3 ether));
        vm.prank(BOB);
        assertTrue(wtao.transferFrom(ALICE, BOB, 0.3 ether));
        assertEq(wtao.balanceOf(ALICE), 0.3 ether);
        assertEq(wtao.balanceOf(BOB), 0.7 ether);
        vm.prank(ALICE);
        vm.expectRevert();
        wtao.withdraw(1 ether);
    }

    function testStakingVault() public {
        MockStakingV2 mock = new MockStakingV2();
        address stakingV2 = address(0x0000000000000000000000000000000000000805);
        vm.etch(stakingV2, address(mock).code);
        TaoStakingVault vault = new TaoStakingVault(stakingV2);
        bytes32 hotkey = bytes32(uint256(0xC01D));
        vm.deal(address(this), 10 ether);
        vault.stake{value: 2 ether}(hotkey, 693);
        MockStakingV2 atPrecompile = MockStakingV2(stakingV2);
        assertEq(atPrecompile.lastAmount(), 2e9);
        assertEq(atPrecompile.lastValue(), 2 ether);
        assertEq(atPrecompile.lastNetuid(), 693);
        vault.unstake(hotkey, 693, 123456);
        assertEq(atPrecompile.lastAmount(), 123456);
        assertEq(atPrecompile.removeCalls(), 1);
        assertEq(vault.stakeOf(hotkey, bytes32(uint256(1)), 693), 777);
        assertEq(vault.totalStakeOnSubnet(bytes32(uint256(1)), 693), 888);
    }

    function testBridge() public {
        MockBalanceTransfer mockBt = new MockBalanceTransfer();
        MockBalance mockBal = new MockBalance();
        address bt = address(0x0000000000000000000000000000000000000800);
        address bal = address(0x000000000000000000000000000000000000080e);
        vm.etch(bt, address(mockBt).code);
        vm.etch(bal, address(mockBal).code);
        TaoBridge bridge = new TaoBridge(bt, bal);
        bytes32 dest = bytes32(uint256(0xDE57));
        vm.deal(address(bridge), 3 ether);
        bridge.sendAll(dest, false);
        MockBalanceTransfer atBt = MockBalanceTransfer(bt);
        assertTrue(atBt.lastDestination() == dest);
        assertTrue(!atBt.lastKeepAlive());
        bridge.sendAmount(dest, 250000000);
        assertEq(atBt.lastAmount(), 250000000);
        assertEq(bridge.freeBalanceOf(dest), 4242);
    }

    function testSubnetOps() public {
        MockSubnet mockSubnet = new MockSubnet();
        MockNeuron mockNeuron = new MockNeuron();
        MockCrowdloan mockCrowdloan = new MockCrowdloan();
        address subnet = address(0x0000000000000000000000000000000000000803);
        address neuron = address(0x0000000000000000000000000000000000000804);
        address crowdloan = address(0x0000000000000000000000000000000000000809);
        vm.etch(subnet, address(mockSubnet).code);
        vm.etch(neuron, address(mockNeuron).code);
        vm.etch(crowdloan, address(mockCrowdloan).code);
        TaoSubnetOps ops = new TaoSubnetOps(subnet, neuron, crowdloan);
        bytes32 hotkey = bytes32(uint256(0xCAFE));
        vm.deal(address(this), 300 ether);
        ops.registerSubnet{value: 237 ether}(hotkey);
        assertEq(MockSubnet(subnet).lastValue(), 237 ether);
        ops.burnedRegister{value: 0.5 ether}(693, hotkey);
        assertEq(MockNeuron(neuron).lastValue(), 0.5 ether);
        ops.contributeCrowdloan{value: 2 ether}(7);
        assertEq(MockCrowdloan(crowdloan).lastAmount(), 2e9);
        (bool member, uint16 uid) = ops.uidOf(693, hotkey);
        assertTrue(member);
        assertEq(uint256(uid), 7);
    }

    function testVesting() public {
        MockERC20 token = new MockERC20(1000 ether);
        address beneficiary = BOB;
        SamuVesting vesting = new SamuVesting(address(token), beneficiary, 1000, 100, 1000, true);
        token.transfer(address(vesting), 1000 ether);
        vm.warp(1050);
        vm.expectRevert();
        vesting.release();
        vm.warp(1100);
        vesting.release();
        assertEq(token.balanceOf(beneficiary), 100 ether);
        vm.warp(1600);
        vesting.release();
        assertEq(token.balanceOf(beneficiary), 600 ether);
        vm.warp(5000);
        vesting.revoke();
        assertEq(token.balanceOf(beneficiary), 1000 ether);
        assertEq(token.balanceOf(address(vesting)), 0);
    }

    function testAirdrop() public {
        MockERC20 token = new MockERC20(1000 ether);
        bytes32 leafA = keccak256(abi.encodePacked(ALICE, uint256(100 ether)));
        bytes32 leafB = keccak256(abi.encodePacked(BOB, uint256(200 ether)));
        bytes32 root = leafA >= leafB
            ? keccak256(abi.encodePacked(leafB, leafA))
            : keccak256(abi.encodePacked(leafA, leafB));
        SamuAirdrop airdrop = new SamuAirdrop(address(token), root, 2000);
        token.transfer(address(airdrop), 300 ether);
        bytes32[] memory proof = new bytes32[](1);
        proof[0] = leafB;
        vm.warp(1500);
        airdrop.claim(ALICE, 100 ether, proof);
        assertEq(token.balanceOf(ALICE), 100 ether);
        vm.expectRevert();
        airdrop.claim(ALICE, 100 ether, proof);
        vm.expectRevert();
        airdrop.sweep(BOB);
        vm.warp(2001);
        airdrop.sweep(BOB);
        assertEq(token.balanceOf(BOB), 200 ether);
    }

    function testSubscriptions() public {
        TaoSubscriptions subs = new TaoSubscriptions(MERCHANT, 1 ether, 100);
        vm.deal(ALICE, 10 ether);
        vm.warp(10000);
        vm.prank(ALICE);
        subs.subscribe{value: 3.5 ether}();
        assertEq(subs.escrow(ALICE), 3.5 ether);
        vm.warp(10250);
        assertEq(subs.dueAmount(ALICE), 2 ether);
        vm.prank(MERCHANT);
        subs.claimFor(ALICE);
        assertEq(MERCHANT.balance, 2 ether);
        assertEq(subs.escrow(ALICE), 1.5 ether);
        vm.warp(10350);
        vm.prank(ALICE);
        subs.cancel();
        assertEq(MERCHANT.balance, 3 ether);
        assertEq(subs.escrow(ALICE), 0);
        assertTrue(!subs.active(ALICE));
    }
}
