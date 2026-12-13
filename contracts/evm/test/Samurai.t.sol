// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {SamuraiToken} from "../src/SamuraiToken.sol";
import {SamuSwap} from "../src/SamuSwap.sol";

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

    function testTokenTwoStepOwnership() public {
        token.transferOwnership(bob);
        // Nominated, not transferred: the owner is unchanged until bob accepts.
        _eq(token.owner() == address(this) ? 1 : 0, 1);
        _eq(token.pendingOwner() == bob ? 1 : 0, 1);
        vm.prank(alice);
        vm.expectRevert();
        token.acceptOwnership();
        vm.prank(bob);
        token.acceptOwnership();
        _eq(token.owner() == bob ? 1 : 0, 1);
        _eq(token.pendingOwner() == address(0) ? 1 : 0, 1);
        // The old owner can no longer nominate.
        vm.expectRevert();
        token.transferOwnership(alice);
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

    // -- Protocol fee ----------------------------------------------------------
    function testFeeDefaultsToZero() public {
        _eq(swap.protocolFeeBps(), 0);
        _eq(swap.accruedFees(), 0);
        require(swap.feeRecipient() == address(this), "fee recipient should default to owner");
    }

    function testSetFeeBpsOwnerOnlyAndBounded() public {
        swap.setFeeBps(100);
        _eq(swap.protocolFeeBps(), 100);
        swap.setFeeBps(500); // at the cap
        _eq(swap.protocolFeeBps(), 500);
        vm.expectRevert();
        swap.setFeeBps(501); // over the cap
        swap.setFeeBps(0); // switch off
        _eq(swap.protocolFeeBps(), 0);
        vm.prank(alice);
        vm.expectRevert();
        swap.setFeeBps(10);
    }

    function testSetFeeRecipientGuards() public {
        swap.setFeeRecipient(bob);
        require(swap.feeRecipient() == bob, "recipient not set");
        vm.expectRevert();
        swap.setFeeRecipient(address(0));
        vm.prank(alice);
        vm.expectRevert();
        swap.setFeeRecipient(alice);
    }

    function testBuyFeeKeepsRateAndTakesOnePercent() public {
        swap.setFeeBps(100);
        vm.deal(alice, 2 ether);
        vm.prank(alice);
        swap.buy{value: 1 ether}(990_000 ether, _future());
        // 1% of 1 TAO is the fee, so 0.99 TAO buys SAMU at the same rate.
        _eq(token.balanceOf(alice), 990_000 ether);
        _eq(swap.accruedFees(), 0.01 ether);
        _eq(swap.samuPerTao(), RATE);
    }

    function testSellFeeComesFromPayout() public {
        swap.setFeeBps(100);
        vm.deal(alice, 2 ether);
        vm.prank(alice);
        swap.buy{value: 1 ether}(0, _future());
        vm.prank(alice);
        token.approve(address(swap), 500_000 ether);
        uint256 before = alice.balance;
        vm.prank(alice);
        swap.sell(500_000 ether, 0.495 ether, _future());
        // 0.5 TAO at the rate, less the 1% fee.
        _eq(alice.balance - before, 0.495 ether);
        _eq(swap.accruedFees(), 0.01 ether + 0.005 ether);
    }

    function testWithdrawFeesSendsToRecipient() public {
        swap.setFeeBps(100);
        swap.setFeeRecipient(bob);
        vm.deal(address(swap), 100 ether);
        vm.deal(alice, 2 ether);
        vm.prank(alice);
        swap.buy{value: 1 ether}(0, _future());
        _eq(swap.accruedFees(), 0.01 ether);
        uint256 before = bob.balance;
        swap.withdrawFees();
        _eq(bob.balance - before, 0.01 ether);
        _eq(swap.accruedFees(), 0);
    }

    // The native balance has two claims: the seller reserve and the fee. A
    // fee must never be paid twice, and the reserve must stay whole.
    function testFeeAndProceedsDoNotOverlap() public {
        swap.setFeeBps(500);
        swap.setFeeRecipient(bob);
        vm.deal(address(swap), 20 ether);
        vm.deal(alice, 1 ether);
        vm.prank(alice);
        swap.buy{value: 1 ether}(0, _future());
        // Balance 21 TAO, inventory 9,050,000 SAMU: reserve 9.05 TAO, fee
        // 0.05 TAO. Proceeds may only take what is above both.
        _eq(swap.sellerBacking(), 9.05 ether);
        _eq(swap.accruedFees(), 0.05 ether);
        _eq(swap.withdrawableExcess(), 21 ether - 9.05 ether - 0.05 ether);
        uint256 ownerBefore = address(this).balance;
        swap.withdrawProceeds(address(this));
        _eq(address(this).balance - ownerBefore, 11.9 ether);
        // The fee is untouched and still counted once.
        _eq(swap.accruedFees(), 0.05 ether);
        _eq(swap.withdrawableExcess(), 0);
        _eq(swap.feeWithdrawable(), 0.05 ether);
        // Taking the fee leaves the reserve exactly whole.
        swap.withdrawFees();
        _eq(swap.accruedFees(), 0);
        _eq(swap.withdrawableExcess(), 0);
        _eq(address(swap).balance, swap.sellerBacking());
    }

    // On a sell the returned SAMU joins the reserve at the gross rate, and
    // the fee is added once beside it. This test pins both numbers, so the
    // fee can never be counted again inside the reserve.
    function testSellFeeIsCountedOnceInBacking() public {
        swap.setFeeBps(100);
        vm.deal(address(swap), 20 ether);
        vm.deal(alice, 1 ether);
        vm.prank(alice);
        swap.buy{value: 1 ether}(0, _future()); // 990,000 SAMU, fee 0.01
        _eq(token.balanceOf(alice), 990_000 ether);
        _eq(swap.sellerBacking(), 9.01 ether);
        _eq(swap.accruedFees(), 0.01 ether);
        _eq(swap.withdrawableExcess(), 21 ether - 9.01 ether - 0.01 ether);
        vm.prank(alice);
        token.approve(address(swap), 990_000 ether);
        vm.prank(alice);
        swap.sell(990_000 ether, 0, _future());
        // Gross 0.99 TAO joins the reserve, the 0.0099 fee is added once.
        _eq(swap.sellerBacking(), 10 ether);
        _eq(swap.accruedFees(), 0.0199 ether);
        _eq(swap.withdrawableExcess(), 20.0199 ether - 10 ether - 0.0199 ether);
    }

    // The regression the review asks for: withdraw every fee, then a seller
    // still gets the full payout.
    function testSellerPaidAfterAllFeesWithdrawn() public {
        swap.setFeeBps(500);
        swap.setFeeRecipient(bob);
        vm.deal(address(swap), 20 ether);
        vm.deal(alice, 3 ether);
        vm.prank(alice);
        swap.buy{value: 1 ether}(0, _future()); // 950,000 SAMU, fee 0.05
        swap.withdrawProceeds(bob); // owner takes proceeds, not the fee
        _eq(swap.accruedFees(), 0.05 ether);
        swap.withdrawFees();
        _eq(swap.accruedFees(), 0);
        _eq(swap.feeWithdrawable(), 0);
        // Every fee has left, and the reserve is still fully backed.
        require(address(swap).balance >= swap.sellerBacking(), "reserve broken");
        _eq(address(swap).balance, swap.sellerBacking());
        vm.prank(alice);
        token.approve(address(swap), 950_000 ether);
        uint256 before = alice.balance;
        vm.prank(alice);
        swap.sell(950_000 ether, 0.9025 ether, _future());
        // 0.95 TAO at the rate, less the 5% fee.
        _eq(alice.balance - before, 0.9025 ether);
    }

    function testWithdrawFeesCappedAtExcess() public {
        swap.setFeeBps(500);
        swap.setFeeRecipient(bob);
        // After the buy: balance 9.06 TAO, inventory 9,050,000 SAMU, so the
        // amount owed to sellers is 9.05 TAO. Only 0.01 TAO may leave.
        vm.deal(address(swap), 8.06 ether);
        vm.deal(alice, 1 ether);
        vm.prank(alice);
        swap.buy{value: 1 ether}(0, _future());
        _eq(swap.accruedFees(), 0.05 ether);
        uint256 before = bob.balance;
        swap.withdrawFees();
        _eq(bob.balance - before, 0.01 ether);
        _eq(swap.accruedFees(), 0.04 ether);
    }

    function testWithdrawFeesRevertsWhenNothingWithdrawable() public {
        swap.setFeeBps(100);
        vm.deal(alice, 1 ether);
        vm.prank(alice);
        swap.buy{value: 1 ether}(0, _future());
        // Balance 1 TAO but sellers are owed 9.01 TAO: no excess, no payout.
        vm.expectRevert();
        swap.withdrawFees();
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

    receive() external payable {}
}
