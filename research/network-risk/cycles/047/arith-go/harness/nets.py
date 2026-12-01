import json, os
HERE = os.path.dirname(os.path.abspath(__file__))
NJ = json.load(open(os.path.normpath(os.path.join(HERE, '..', '..', '..', '..', 'state', 'networks.json'))))
BY = {n['name']: n for n in NJ['networks']}
# Go-family networks per cycles/047/engine-map/engines.json (core geth-fork:* or libevm; Celo answers from two engines)
GO = [('Celo', 'celo', 'celo-op-geth v132 (1/10 backends) + celo revm (9/10)'),
      ('Arbitrum One', 'arbitrum', 'nitro geth fork v132'),
      ('Robinhood Chain', 'robinhood', 'nitro geth fork v132 (arm64+amd64)'),
      ('Elysium', 'elysium', 'nitro geth fork v132 (local build)'),
      ('Polygon', 'polygon', 'bor v132 + mulmod memo + switch dispatch'),
      ('BNB Smart Chain', 'bsc', 'bsc v132'),
      ('Avalanche', 'avalanche', 'libevm v124')]
def url(name):
    return BY[name]['rpc']
