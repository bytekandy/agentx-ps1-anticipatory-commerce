"""Typed shapes of everything the interface sends and receives (Pydantic).

FastAPI turns these into the OpenAPI document (`/openapi.json`) and the interactive docs (`/docs`),
and checks every response against them, so the documented contract and the real payloads are one
thing. `tests/test_server_models.py` checks that no model lags behind the service's events.
"""
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class Product(BaseModel):
    product_id: str
    title: str
    brand: str
    category: str
    colour: str
    size: Optional[str] = None
    price: int
    description: str = ""


class WordNote(BaseModel):
    """What the agent made of one word (see `anticipatory/explain.py`)."""
    word: str
    verdict: Literal["understood", "corrected", "translated", "guessed", "cue", "correction cue",
                     "not in the shop", "ignored"]
    detail: str = Field(description="A short sentence, e.g. 'colour = navy'")


class Trace(BaseModel):
    """The agent's own record for one word."""
    index: int = Field(description="1-based position of the word")
    word: str
    filters: Dict[str, Any] = Field(description="The reading so far; null = not mentioned")
    confidence: float
    settled: bool = Field(description="False while the reading may still change")
    correction_pending: bool
    pending_slots: List[str]
    searched: bool = Field(description="A counted search was made after this word")
    n_candidates: Optional[int] = None
    action: Literal["wait", "commit"]
    product_id: Optional[str] = None
    risk: Optional[float] = Field(None, description="Estimated chance a commit is wrong")
    reason: str
    unresolved: List[str] = Field(description='Constraints nothing in the shop answers, e.g. ["brand: nike"]')
    notes: List[WordNote] = Field(description="What the agent made of the word just heard (empty past the live window)")
    holding_back: Optional[str] = Field(None, description="Why the agent is not ready to commit yet, if it is waiting")


class Commit(BaseModel):
    seq: int
    product_id: str
    product: Optional[Product] = None


class StartEvent(BaseModel):
    type: Literal["start"]
    version: int
    agent: str
    request_id: Any = None
    text: Optional[str] = None
    words: Optional[List[str]] = None


class WordEvent(BaseModel):
    type: Literal["word"]
    version: int
    seq: int
    word: str
    trace: Trace
    commit: Optional[Commit] = Field(None, description="Set only on the word where the agent commits")
    committed: Optional[Commit] = Field(None, description="Set on the commit word and every later word")
    searches: int


class Evaluation(BaseModel):
    """The kit's own scoring of a replayed dev request."""
    target: str
    target_product: Optional[Product] = None
    correct: bool
    wrong_commits: int
    early_words: int
    early_share: float
    oracle_share: Optional[float] = None
    searches: int
    score: float
    gold_filters: Optional[Dict[str, Any]] = None


class FinalEvent(BaseModel):
    type: Literal["final"]
    version: int
    words: int
    final_product_id: Optional[str] = None
    product: Optional[Product] = None
    filters: Dict[str, Any]
    unresolved: List[str]
    commit: Optional[Commit] = None
    searches: int
    evaluation: Optional[Evaluation] = None
    guess_warning: Optional[str] = Field(None, description="Set when the answer is only a guess: nothing in the request "
                                                           "named a product, or nothing asked for is in the answer")
    not_matched: List[str] = Field(description="What was asked for that the answer does not have (a filter the search "
                                               "had to give up), e.g. [\"colour: asked blue, the answer is black\"]")


class DoneEvent(BaseModel):
    type: Literal["done"]
    version: int


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorBody(BaseModel):
    error: ErrorDetail


class RunRequest(BaseModel):
    """The words so far (stateless): the whole request goes in every call."""
    words: List[str] = Field(description="The request so far, one entry per word, exactly as typed")
    agent: Literal["hybrid", "heuristic", "learned"] = "hybrid"
    request_id: Any = None
    max_wasted_searches: Optional[int] = Field(
        None, ge=0, le=10,
        description="Stretch goal: cap the searches made while the request arrives (0 = never search early, so "
                    "no early commit; null = no limit). The whole request then uses at most this many plus one "
                    "searches, plus any the final check needs to relax a failing search.")


class CataloguePage(BaseModel):
    query: str
    total: int
    offset: int
    items: List[Product]


class UploadRequest(BaseModel):
    """A test file to keep for this server run: `data` is the file's text."""
    name: str = Field(description="The file name, shown back to the person")
    data: str = Field(description="dev.jsonl format: one JSON object per line (or a JSON array) with `words` or "
                                   "`text`, and `target` (a product id) to be scored; `id`, `filters`, `earliest`, `tags` optional")


class UploadResult(BaseModel):
    set: Literal["upload"]
    name: str
    requests: int
    scorable: int = Field(description="Requests with a `target` the catalogue knows: only these are scored")
    skipped: List[Dict[str, Any]] = Field(description="Up to 20 lines that had no words, with the reason")


class FeedbackRequest(BaseModel):
    """The shopper accepted this product for this request."""
    words: List[str]
    product_id: str


class FeedbackResult(BaseModel):
    learned: List[Any] = Field(description="What was remembered: {word, slot, value}; empty if nothing")


class RunResult(BaseModel):
    events: List[Any] = Field(description="start, one word event per word, then final")


class Health(BaseModel):
    status: Literal["ok"]


class Limits(BaseModel):
    max_words: int
    max_word_chars: int
    max_text_chars: int
    max_body_bytes: int


class Info(BaseModel):
    version: int
    agents: List[str]
    default_agent: str
    products: int
    datasets: Dict[str, int]
    upload: Optional[Dict[str, Any]] = Field(None, description="The uploaded test file, {name, requests}, or null")
    break_even_risk: float
    limits: Limits
    python: str
    auth_required: bool = False


class ExampleItem(BaseModel):
    id: str
    text: str
    tags: List[str]
    words: int


class ExamplesPage(BaseModel):
    set: str
    total: int
    offset: int
    items: List[ExampleItem]


class ExampleDetail(BaseModel):
    id: str
    set: str
    text: str
    words: List[str]
    tags: List[str]
    gold_filters: Optional[Dict[str, Any]] = None
    target: Optional[str] = None
    target_product: Optional[Product] = None
    earliest: Optional[int] = None


class Summary(BaseModel):
    requests: int
    accuracy: float
    wrong_commits: int
    requests_with_wrong_commit: int
    early_words: float
    early_share: float
    oracle_share: Optional[float] = None
    searches: float
    wasted: float
    score: float


class ResultRow(BaseModel):
    id: str
    tags: List[str]
    words: int
    correct: bool
    final: Optional[str] = None
    target: str
    commits: List[List[Any]]
    wrong_commits: int
    early_words: int
    score: float


class Results(BaseModel):
    set: str
    summary: Summary
    by_tag: Dict[str, Summary]
    baseline: Summary
    requests: List[ResultRow]
