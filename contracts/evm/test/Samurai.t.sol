// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {SamuraiToken} from "../SamuraiToken.sol";
import {SamuSwap} from "../SamuSwap.sol";

interface Vm {
    function deal(address account, uint256 newBalance) external;
    function prank(address msgSender) external;
    function expectRevert() external;
}

contract SamuraiTest {
    Vm internal constant vm = Vm(0x7109709ECfa91a80626fF3989D68f67F5b1DD12D);

    SamuraiToken internal token;
    SamuSwap internal swap;
    address internal constant alice = address(0xA11CE);
    address internal constant bob = address(0xB0B);
    uint256 internal constant RATE = 1e24; // 1,000,000 whole SAMU per 1 TAO

    function setUp() public {
        token = new SamuraiToken();
        swap = new SamuSwap(address(token), RATE);
        token.transfer(address(swap), 10_000_000 ether);
    }

    function _eq(uint256 a, uint256 b) internal pure {
        require(a == b, "assertEq failed");
    }

    function _future() internal view returns (uint256) {
        return block.timestamp + 1000;
    }

    // -- SamuraiToken guards -------------------------------------------------
    function testTokenZeroTransferReverts() public {
        vm.expectRevert();
        token.transfer(address(0), 1);
    }

    function testTokenApproveZeroSpenderReverts() public {
        vm.expectRevert();
        token.approve(address(0), 1);
    }

    function testTokenOwnershipZeroReverts() public {
        vm.expectRevert();
        token.transferOwnership(address(0));
    }

    // -- SamuSwap constructor / rate guards ----------------------------------
    function testSwapConstructorZeroRateReverts() public {
        vm.expectRevert();
        new SamuSwap(address(token), 0);
    }

    function testSwapConstructorZeroTokenReverts() public {
        vm.expectRevert();
        new SamuSwap(address(0), RATE);
    }

    function testSetRateZeroReverts() public {
        vm.expectRevert();
        swap.setRate(0);
    }

    function testSetRateBeyondBandReverts() public {
        vm.expectRevert();
        swap.setRate(3 * RATE); // +200% exceeds +/-50% band
    }

    function testSetRateWithinBandOk() public {
        swap.setRate(RATE * 3 / 2);
        _eq(swap.samuPerTao(), RATE * 3 / 2);
    }

    // -- Two-step ownership ---------------------------------------------------
    function testTwoStepOwnership() public {
        swap.transferOwnership(bob);
        _eq(swap.owner() == bob ? 1 : 0, 0); // not yet transferred
        vm.prank(alice);
        vm.expectRevert();
        swap.acceptOwnership();
        vm.prank(bob);
        swap.acceptOwnership();
        _eq(swap.owner() == bob ? 1 : 0, 1);
    }

    // -- Buy/sell protection --------------------------------------------------
    function testBuySlippageReverts() public {
        vm.deal(alice, 10 ether);
        vm.prank(alice);
        vm.expectRevert();
        swap.buy{value: 1 ether}(1_000_001 ether, _future());
    }

    function testBuyDeadlinePassedReverts() public {
        vm.deal(alice, 10 ether);
        vm.prank(alice);
        vm.expectRevert();
        swap.buy{value: 1 ether}(0, block.timestamp - 1);
    }

    function testBuySellRoundtrip() public {
        vm.deal(alice, 2 ether);
        vm.prank(alice);
        swap.buy{value: 1 ether}(999_000 ether, _future());
        _eq(token.balanceOf(alice), 1_000_000 ether);
        vm.prank(alice);
        token.approve(address(swap), 500_000 ether);
        uint256 before = alice.balance;
        vm.prank(alice);
        swap.sell(500_000 ether, 0.4 ether, _future());
        _eq(alice.balance - before, 0.5 ether);
    }

    function testSellSlippageReverts() public {
        vm.deal(alice, 2 ether);
        vm.prank(alice);
        swap.buy{value: 1 ether}(0, _future());
        vm.prank(alice);
        token.approve(address(swap), 500_000 ether);
        vm.prank(alice);
        vm.expectRevert();
        swap.sell(500_000 ether, 0.6 ether, _future());
    }

    // -- Withdrawal capped at excess over sell obligations --------------------
    function testWithdrawCappedAtExcess() public {
        vm.deal(address(swap), 100 ether);
        // Inventory 10,000,000 SAMU at RATE=1e24 => obligation 10 ether.
        _eq(swap.withdrawableExcess(), 90 ether);
        vm.expectRevert();
        swap.withdrawProceeds(bob, 91 ether);
        swap.withdrawProceeds(bob, 90 ether);
        _eq(address(swap).balance, 10 ether);
        _eq(bob.balance, 90 ether);
    }
}
