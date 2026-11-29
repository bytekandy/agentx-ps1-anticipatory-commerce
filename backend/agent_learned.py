"""Entry point with the learned risk model:  python evaluate.py --agent agent_learned.py

Same agent as `agent.py`, but the commit policy asks the logistic-regression risk model
(`anticipatory/data/risk_model.json`) alone, without the hand-coded rules for fresh values.
It scores higher on dev but makes wrong commits on corrections; see `docs/assumptions-and-data.md`.
"""
from anticipatory.agent import AnticipatoryAgent
from anticipatory.config import DEFAULT_CONFIG, with_search_limit
from anticipatory.policy import ToolsCatalog
from anticipatory.risk import LearnedRisk


class Agent(AnticipatoryAgent):
    def __init__(self, tools, max_wasted_searches=None):
        super().__init__(ToolsCatalog(tools), with_search_limit(DEFAULT_CONFIG, max_wasted_searches),
                         risk_model=LearnedRisk.from_file())
