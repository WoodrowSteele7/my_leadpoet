import bittensor as bt
import os
from neurons.miner import Miner

NETUID = int(os.getenv("NETUID", 71))
NETWORK = os.getenv("NETWORK", "finney")
WALLET_NAME = os.getenv("WALLET_NAME", "toffee")
WALLET_HOTKEY = os.getenv("WALLET_HOTKEY", "toffee_hotkey")


def ensure_registered(
    wallet_name: str,
    wallet_hotkey: str,
    netuid: int,
    network: str = "finney",
    skip_registration: bool = False,
):
    """
    Check if hotkey is registered. If not, optionally register it.
    
    Args:
        wallet_name: Wallet name
        wallet_hotkey: Hotkey name
        netuid: Subnet ID
        network: Network (finney/test)
        skip_registration: If True, skip registration attempt and just return wallet/subtensor
    """
    wallet = bt.Wallet(
        name=wallet_name,
        hotkey=wallet_hotkey,
    )

    subtensor = bt.Subtensor(network=network)
    hotkey_ss58 = wallet.hotkey.ss58_address

    # Check registration status (doesn't require password)
    is_registered = subtensor.is_hotkey_registered(
        netuid=netuid,
        hotkey_ss58=hotkey_ss58,
    )

    if is_registered:
        bt.logging.info(
            f"✅ Hotkey {hotkey_ss58} already registered on subnet {netuid}"
        )
        return wallet, subtensor

    # Not registered
    bt.logging.warning(
        f"⚠️ Hotkey {hotkey_ss58} not registered on subnet {netuid}"
    )
    bt.logging.info(
        "💡 You can verify registration with: btcli subnet list --netuid 71"
    )
    
    if skip_registration:
        bt.logging.info(
            "ℹ️ Skipping registration attempt (skip_registration=True). "
            "The miner will check registration status on startup."
        )
        return wallet, subtensor

    # Attempt to register (requires wallet password)
    try:
        # Get current registration cost (dynamic burn amount)
        try:
            burn_result = subtensor.query_subtensor("Burn", params=[netuid])
            burn_rao = float(burn_result.value) if hasattr(burn_result, 'value') else float(burn_result)
            burn_cost_tao = burn_rao / 1e9  # Convert RAO to TAO
            bt.logging.info(f"Current registration cost: {burn_cost_tao:.9f} TAO (dynamic burn)")
        except Exception as e:
            bt.logging.warning(f"Could not fetch registration cost: {e}")
            # Fallback: use a conservative estimate (registration costs vary, typically 0.01-0.1 TAO)
            burn_cost_tao = 0.1
            bt.logging.info(f"Using estimated registration cost: {burn_cost_tao:.6f} TAO")
        
        # Check balance (requires password to decrypt coldkey)
        bt.logging.info("Checking coldkey balance (requires wallet password)...")
        balance = subtensor.get_balance(wallet.coldkey.ss58_address)
        balance_tao = balance.tao if hasattr(balance, 'tao') else float(balance)
        bt.logging.info(f"Coldkey balance: {balance_tao} TAO")

        # Add small buffer (0.01 TAO) for transaction fees
        required_tao = burn_cost_tao + 0.01
        if balance_tao < required_tao:
            raise RuntimeError(
                f"❌ Not enough TAO to register hotkey "
                f"(need {required_tao:.9f} TAO for registration + fees, have {balance_tao:.6f} TAO). "
                f"Current registration cost: {burn_cost_tao:.9f} TAO (dynamic)"
            )

        bt.logging.info("🚀 Registering hotkey...")
        subtensor.register(
            netuid=netuid,
            wallet=wallet,
        )

        bt.logging.success("🎉 Registration successful")
        return wallet, subtensor
    except RuntimeError:
        # Re-raise RuntimeError (not enough TAO) as-is
        raise
    except Exception as e:
        bt.logging.error(f"❌ Registration failed: {e}")
        bt.logging.warning(
            "⚠️ Registration check failed. This might mean:"
        )
        bt.logging.warning(
            "   1. You're already registered (check with: btcli subnet list --netuid 71)"
        )
        bt.logging.warning(
            "   2. Wallet password was incorrect"
        )
        bt.logging.warning(
            "   3. Network connection issue"
        )
        bt.logging.info(
            "💡 Tip: If you're already registered, run with SKIP_REGISTRATION=true to skip this check"
        )
        raise

def main():
    NETUID = 71
    NETWORK = "finney"

    WALLET_NAME = "toffee"
    WALLET_HOTKEY = "toffee_hotkey"
    
    # Set SKIP_REGISTRATION=True in environment to skip registration check
    # Set ALLOW_UNREGISTERED=True to continue running even if not registered
    SKIP_REGISTRATION = os.getenv("SKIP_REGISTRATION", "true").lower() == "true"  # Default to True
    ALLOW_UNREGISTERED = os.getenv("ALLOW_UNREGISTERED", "true").lower() == "true"  # Default to True

    # Only check registration if explicitly requested
    if not SKIP_REGISTRATION:
        try:
            wallet, subtensor = ensure_registered(
                wallet_name=WALLET_NAME,
                wallet_hotkey=WALLET_HOTKEY,
                netuid=NETUID,
                network=NETWORK,
                skip_registration=False,
            )
        except Exception as e:
            if not ALLOW_UNREGISTERED:
                bt.logging.error(f"Registration check failed and ALLOW_UNREGISTERED=false: {e}")
                raise
            bt.logging.warning(f"Registration check failed, but continuing anyway: {e}")

    # 🔽 continue with normal miner startup
    # Create config object for Miner (must match BaseMinerNeuron expected format)
    config = bt.Config()
    config.wallet_name = WALLET_NAME  # BaseMinerNeuron expects wallet_name (not wallet.name)
    config.wallet_hotkey = WALLET_HOTKEY  # BaseMinerNeuron expects wallet_hotkey (not wallet.hotkey)
    config.wallet = bt.Config()
    config.wallet.name = WALLET_NAME
    config.wallet.hotkey = WALLET_HOTKEY
    config.wallet.path = os.getenv("WALLET_PATH", "~/.bittensor/wallets")
    config.subtensor = bt.Config()
    config.subtensor.network = NETWORK
    config.netuid = NETUID
    
    # Create miner
    miner = Miner(config=config)
    
    # Check registration status
    print("🔍 Checking miner registration...")
    print(f"   Wallet: {miner.wallet.hotkey.ss58_address}")
    print(f"   NetUID: {config.netuid}")
    print(f"   UID: {miner.uid}")
    
    if miner.uid is None:
        if not ALLOW_UNREGISTERED:
            print("❌ Miner is not registered on the network!")
            print("   Please register your wallet on subnet 71 first.")
            print("   Or set ALLOW_UNREGISTERED=true to continue anyway.")
            return
        
        print("⚠️ Miner is not registered on the network, but continuing anyway...")
        print("   The miner will run in 'local mode' - sourcing leads but not receiving validator requests.")
        print("   Register with: btcli subnet register --netuid 71 --wallet.name toffee --wallet.hotkey toffee_hotkey")
    else:
        print(f"✅ Miner registered with UID: {miner.uid}")
    
    # Start the sourcing loop even if not registered
    import asyncio
    import threading
    import time
    
    miner_thread = None
    was_registered = miner.uid is not None
    
    def start_axon_if_registered():
        """Start Bittensor axon if miner is registered"""
        if miner.uid is not None:
            try:
                print("🚀 Starting Bittensor miner axon...")
                print("   Syncing metagraph...")
                miner.sync()
                print(f"   Current block: {miner.block}")
                print(f"   Metagraph has {len(miner.metagraph.axons)} axons")
                print(f"   My axon should be at index {miner.uid}")
                miner.run()
            except Exception as e:
                print(f"❌ Error in miner.run(): {e}")
                import traceback
                traceback.print_exc()
    
    # Start Bittensor miner in background thread (only if registered)
    if was_registered:
        miner_thread = threading.Thread(target=start_axon_if_registered, daemon=True)
        miner_thread.start()
        time.sleep(3)
    
    # Run the sourcing loop in the main thread (works even if not registered)
    async def run_sourcing():
        from neurons.miner import run_miner as run_miner_sourcing
        miner_hotkey = miner.wallet.hotkey.ss58_address
        interval = 60
        queue_maxsize = 1000
        
        # Check for registration periodically if not registered
        check_registration_interval = 300  # Check every 5 minutes
        last_registration_check = time.time()
        
        async def check_and_start_axon():
            """Periodically check if miner got registered and start axon"""
            nonlocal miner_thread, was_registered
            while True:
                await asyncio.sleep(check_registration_interval)
                
                # Re-check registration status
                try:
                    miner.sync()  # Sync metagraph to get latest UID
                    current_uid = miner.uid
                    
                    if current_uid is not None and not was_registered:
                        # ═══════════════════════════════════════════════════════════════
                        # 🎉 REGISTRATION SUCCESS ALERT 🎉
                        # ═══════════════════════════════════════════════════════════════
                        print("\n" + "="*70)
                        print("🎉" + " "*20 + "REGISTRATION SUCCESS!" + " "*20 + "🎉")
                        print("="*70)
                        print(f"✅ Your hotkey is now registered on subnet 71!")
                        print(f"✅ UID: {current_uid}")
                        print(f"✅ Hotkey: {miner.wallet.hotkey.ss58_address}")
                        print("="*70)
                        print("🛑 Stopping bot to alert you...")
                        print("="*70 + "\n")
                        
                        # Optional: Beep alert (if system supports it)
                        try:
                            import sys
                            if sys.platform == "linux":
                                # Linux beep (multiple beeps for attention)
                                for _ in range(3):
                                    os.system("echo -e '\a'")
                                    await asyncio.sleep(0.3)
                            elif sys.platform == "darwin":
                                # macOS beep
                                os.system("afplay /System/Library/Sounds/Glass.aiff 2>/dev/null || echo -e '\a'")
                            elif sys.platform == "win32":
                                # Windows beep
                                import winsound
                                for _ in range(3):
                                    winsound.Beep(1000, 300)
                                    await asyncio.sleep(0.3)
                        except Exception:
                            pass  # Beep is optional, don't fail if it doesn't work
                        
                        print("="*70)
                        print("✅ Registration detected successfully!")
                        print("✅ Please restart the bot to start the full miner.")
                        print("="*70)
                        print("   Run: python bot/bot.py")
                        print("="*70 + "\n")
                        
                        # Stop the bot by cancelling the sourcing task
                        raise KeyboardInterrupt("Registration detected - stopping bot to alert user")
                    elif current_uid is None and was_registered:
                        print("⚠️ Registration lost (deregistered)")
                        was_registered = False
                except Exception as e:
                    print(f"⚠️ Error checking registration: {e}")
        
        # Start registration checker if not registered
        if not was_registered:
            asyncio.create_task(check_and_start_axon())
            print("🔄 Will check for registration every 5 minutes...")
        
        await run_miner_sourcing(miner, miner_hotkey, interval, queue_maxsize)
    
    print("🔄 Starting lead sourcing loop...")
    if not was_registered:
        print("   (Running in local mode - will auto-detect when you register)")
        print("   Register with: btcli subnet register --netuid 71 --wallet.name toffee --wallet.hotkey toffee_hotkey")
    print("   Press Ctrl+C to stop")
    
    # Run the sourcing loop
    try:
        asyncio.run(run_sourcing())
    except KeyboardInterrupt as e:
        if "Registration detected" in str(e):
            print("\n✅ Bot stopped after detecting registration.")
            print("   You can now restart it to run the full miner.")
        else:
            print("\n🛑 Stopping miner...")
            miner.stop()


if __name__ == "__main__":
    main()
