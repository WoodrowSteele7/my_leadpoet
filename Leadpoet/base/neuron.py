import bittensor as bt
import argparse
import asyncio

class BaseNeuron:
    @classmethod
    def add_args(cls, parser: argparse.ArgumentParser):
        pass

    def __init__(self, config=None):
        if config is None:
            config = bt.config()
        self.config = config
        self.wallet = bt.Wallet(config=self.config)
        bt.logging.debug("Initializing subtensor for real network")
        
        # ════════════════════════════════════════════════════════════
        # PROXY BYPASS FOR BITTENSOR WEBSOCKET
        # ════════════════════════════════════════════════════════════
        # Workers use HTTP proxies for API calls (different IPs), but websocket
        # connections to Bittensor must bypass the proxy (proxies don't support websockets)
        # Temporarily unset proxy env vars for Bittensor init, then restore them
        import os
        proxy_env_vars = ['HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy']
        saved_proxies = {}
        for var in proxy_env_vars:
            if var in os.environ:
                saved_proxies[var] = os.environ[var]
                del os.environ[var]
        
        try:
            if not hasattr(self.config, 'subtensor') or not hasattr(self.config.subtensor, 'chain_endpoint'):
                self.config.subtensor = bt.Config()
                self.config.subtensor.network = "test"
                self.config.subtensor.chain_endpoint = "wss://test.finney.opentensor.ai:443"
            self.subtensor = bt.Subtensor(config=self.config)
            bt.logging.info(f"Subtensor initialized, endpoint: {self.subtensor.chain_endpoint}, network: {self.config.subtensor.network}")
        except Exception as e:
            bt.logging.error(f"Failed to initialize bt.Subtensor: {e}")
            raise RuntimeError(f"Subtensor initialization failed: {e}")
        finally:
            # Restore proxy environment variables for API calls
            for var, value in saved_proxies.items():
                os.environ[var] = value
        
        self.metagraph = bt.Metagraph(netuid=self.config.netuid, subtensor=self.subtensor)
        
        # ════════════════════════════════════════════════════════════
        # METAGRAPH REGISTRATION VALIDATION (FAIL-FAST)
        # ════════════════════════════════════════════════════════════
        # Ensure hotkey is actually registered in metagraph before proceeding
        try:
            hotkey_ss58 = self.wallet.hotkey.ss58_address
            if hotkey_ss58 not in self.metagraph.hotkeys:
                bt.logging.error(
                    f"❌ FATAL: Hotkey {hotkey_ss58} NOT registered in metagraph for netuid {self.config.netuid}\n"
                    f"   Register with: btcli subnet register --netuid {self.config.netuid} --wallet.name {self.config.wallet.name} --wallet.hotkey {self.config.wallet.hotkey}"
                )
                raise RuntimeError(f"Hotkey {hotkey_ss58} not registered on subnet {self.config.netuid}")
            
            # Get UID from metagraph
            uid_index = self.metagraph.hotkeys.index(hotkey_ss58)
            stake = self.metagraph.S[uid_index].item()
            bt.logging.success(
                f"✅ Hotkey registered in metagraph\n"
                f"   UID: {uid_index}\n"
                f"   Stake: {stake:.4f} TAO\n"
                f"   Hotkey: {hotkey_ss58}"
            )
        except ValueError as e:
            bt.logging.error(f"❌ FATAL: Hotkey not found in metagraph hotkeys list: {e}")
            raise RuntimeError(f"Hotkey registration validation failed: {e}")
        except Exception as e:
            bt.logging.error(f"❌ FATAL: Metagraph validation error: {e}")
            raise RuntimeError(f"Metagraph validation failed: {e}")
        
        self.step = 0
        self.block = self.subtensor.get_current_block()
        self.should_exit = False
        self.is_running = False
        self.thread = None
        self.lock = asyncio.Lock()

    def config_neuron(self, path: str):
        if not hasattr(self.config, 'neuron') or self.config.neuron is None:
            self.config.neuron = bt.Config()
            self.config.neuron.axon_off = False
            self.config.neuron.num_concurrent_forwards = 1
            self.config.neuron.full_path = path
            self.config.neuron.moving_average_alpha = 0.1
            self.config.neuron.sample_size = 5
            bt.logging.debug("Initialized config.neuron with defaults")

    def config_axon(self, port: int):
        if not hasattr(self.config, 'axon') or self.config.axon is None:
            self.config.axon = bt.Config()
            self.config.axon.ip = "0.0.0.0"
            self.config.axon.port = port
            bt.logging.debug("Initialized config.axon with default values")

    def sync(self):
        self.metagraph.sync(subtensor=self.subtensor)