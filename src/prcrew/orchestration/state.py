"""LangGraph state shared by the crew's nodes (typed artifacts only, never raw chat history)."""

from __future__ import annotations

from typing import TypedDict

from prcrew.domain import Attempt, FileEdit, IssueSpec, Localization, Review, RunStatus, TestReport


class CrewState(TypedDict, total=False):
    issue_text: str                 # raw, untrusted — read only by Triage (team) / Solo
    spec: IssueSpec
    graph_block: str
    localization: Localization
    regression_test: str            # test code, kept only if it reproduced the issue
    contested_tests: list[str]      # crew-written tests dropped because every original test passed without them
    pending_edits: list[FileEdit]
    attempts: list[Attempt]
    feedback: str                   # only the latest failure, never the whole history
    last_tests: TestReport
    review: Review
    branch: str
    approved: bool
    pr_url: str
    status: RunStatus
    error: str
    solo_summary: str
    edited_files: list[str]
