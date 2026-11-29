"""Anticipatory commerce agent: predicts a shopper's filters word by word and commits early.

Standard library only (`speech.py` imports the optional `vosk` only when speech is asked for).
Modules, in the order a word meets them:

    config        all tunable numbers, as frozen dataclasses grouped per area
    grammar       the small closed classes of words that say what a number or a phrase means
    tokens        word normalisation (case, punctuation, rupee forms) and English word frequencies
    correction    typos, Hindi words, possessives and misspelt brands rewritten before reading
                  (with the romanisation key and the Hinglish dictionary)
    spelling      noisy-channel spelling correction (with the keyboard distance table)
    numbers       price and size numbers: digits, "3.5k", English and Hindi number words
    sizes         letter sizes said in words ("extra large", "2xl"), read by rule
    lexicon       vocabulary from the catalogue, WordNet and Wikidata
    slots         slot mentions (category, colour, brand, size, prices) from the words so far
    unknown       constraints we cannot represent: unknown brand, size, colour or style
    state         filter state: one belief per slot, revisions, pending corrections and numbers
    risk          how likely a commit is to be wrong: HeuristicRisk, LearnedRisk, HybridRisk
    policy        the catalogue port (counted searches, test stand-in), and when to search and commit
    agent         the orchestrator (kit Agent interface) and its per-word trace record
    explain       what the agent made of each word, in plain words
    learned       optional words taught by earlier requests (not used unless a file exists)
    speech        speech to words (optional, for the terminal and the server)
    phonetic      brand names put back by sound (optional, for speech)
"""
