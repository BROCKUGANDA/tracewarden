// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @title WrappedTAO
/// @notice Canonical WETH9-style wrapper for native TAO on Bittensor EVM
///         (chain 964 mainnet / 945 testnet), solc 0.8.24 build.
/// @dev ABI-compatible with Uniswap V2 Router02's IWETH (deposit/withdraw/
///      transfer/approve/balanceOf). 1 WTAO = 1 native TAO (1e18 wei units).
///      This is the first-class replacement for the vendored 0.6.6 WETH9;
///      the testnet-945 deployment still reports "Wrapped Ether"/"WETH"
///      (see dex-manifest.json notes) — deploy this contract for mainnet.
contract WrappedTAO {
    string public constant name = "Wrapped TAO";
    string public constant symbol = "WTAO";
    uint8 public constant decimals = 18;

    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    uint256 public totalSupply;

    event Transfer(address indexed from, address indexed to, uint256 value);
    event Approval(address indexed owner, address indexed spender, uint256 value);
    event Deposit(address indexed dst, uint256 wad);
    event Withdrawal(address indexed src, uint256 wad);

    error InsufficientBalance(uint256 available, uint256 requested);
    error InsufficientAllowance(uint256 available, uint256 requested);
    error TransferFailed();

    receive() external payable {
        deposit();
    }

    function deposit() public payable {
        balanceOf[msg.sender] += msg.value;
        totalSupply += msg.value;
        emit Deposit(msg.sender, msg.value);
        emit Transfer(address(0), msg.sender, msg.value);
    }

    function withdraw(uint256 wad) public {
        if (wad > balanceOf[msg.sender]) revert InsufficientBalance(balanceOf[msg.sender], wad);
        balanceOf[msg.sender] -= wad;
        totalSupply -= wad;
        (bool ok,) = msg.sender.call{value: wad}("");
        if (!ok) revert TransferFailed();
        emit Withdrawal(msg.sender, wad);
        emit Transfer(msg.sender, address(0), wad);
    }

    function approve(address spender, uint256 wad) public returns (bool) {
        allowance[msg.sender][spender] = wad;
        emit Approval(msg.sender, spender, wad);
        return true;
    }

    function transfer(address to, uint256 wad) public returns (bool) {
        return transferFrom(msg.sender, to, wad);
    }

    function transferFrom(address from, address to, uint256 wad) public returns (bool) {
        if (wad > balanceOf[from]) revert InsufficientBalance(balanceOf[from], wad);
        if (from != msg.sender) {
            uint256 allowed = allowance[from][msg.sender];
            if (wad > allowed) revert InsufficientAllowance(allowed, wad);
            if (allowed != type(uint256).max) allowance[from][msg.sender] = allowed - wad;
        }
        balanceOf[from] -= wad;
        balanceOf[to] += wad;
        emit Transfer(from, to, wad);
        return true;
    }
}
