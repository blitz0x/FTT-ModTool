"""Product branding and the currently supported game target.

The existing New Vegas backend is the only implemented backend. Future targets
must provide their own record, asset, project and deployment compatibility.
"""
from dataclasses import dataclass

PRODUCT_NAME = 'FTT ModTool'
LEGACY_PRODUCT_NAME = 'NVF ModTool'
PLUGIN_AUTHORS = (PRODUCT_NAME, LEGACY_PRODUCT_NAME)

@dataclass(frozen=True)
class GameTarget:
    id: str
    name: str
    runtime: str
    master: str

    @property
    def label(self):
        return f'{self.name} / {self.runtime}'

CURRENT_GAME = GameTarget('falloutnv', 'Fallout: New Vegas', 'NVForever', 'FalloutNV.esm')
SUPPORTED_GAMES = (CURRENT_GAME,)
