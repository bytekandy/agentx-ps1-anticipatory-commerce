"""Entry point with the hand-coded rules only:  python evaluate.py --agent agent_heuristic.py

The Stage 5 policy, kept as the safe reference the hybrid is measured against.
"""
from anticipatory.agent import AnticipatoryAgent
from anticipatory.config import DEFAULT_CONFIG, with_search_limit
from anticipatory.policy import ToolsCatalog


class Agent(AnticipatoryAgent):
    def __init__(self, tools, max_wasted_searches=None):
        super().__init__(ToolsCatalog(tools), with_search_limit(DEFAULT_CONFIG, max_wasted_searches))
