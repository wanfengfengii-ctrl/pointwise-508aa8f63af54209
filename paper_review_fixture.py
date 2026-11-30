import json
from pathlib import Path
from tempfile import TemporaryDirectory

from tests.transport import Desks
from wire import request_json


def prepare(host):
    scope = {"session_id": "PAPER01"}
    host("/session", {**scope, "name": "报名纸单复核演练", "enablement": {"desk": "入口志愿台"}})
    topic = {"topic_id": "sign-up", "title": "报名"}
    papers = {}
    for label, responder in (("A", "甲"), ("B", "乙")):
        receipt = host("/question", {**scope, "receipt_id": "paper-" + label, "text": "在哪里报名？"})
        question_id = receipt["question_id"]
        preview = host("/bundle", {**scope, "topic": topic, "question_ids": [question_id]})
        bundle_id = preview["bundle_id"]
        assignment = host("/assign", {"bundle_id": bundle_id, "operation_id": "assign-" + label,
                                      "responder": responder})
        if assignment["status"] != "assigned" or assignment["question_ids"] != [question_id]:
            raise AssertionError(assignment)
        papers[label] = {"question_id": question_id, "bundle_id": bundle_id, "responder": responder}
    if papers["A"]["question_id"] == papers["B"]["question_id"]:
        raise AssertionError(papers)
    return scope, papers


def draft(paper, submission_id, body):
    return {"bundle_id": paper["bundle_id"], "responder": paper["responder"],
            "submission_id": submission_id,
            "drafts": [{"question_id": paper["question_id"], "text": body}]}


def run_v1(host, publication):
    scope, papers = prepare(host)
    b = draft(papers["B"], "y1", "请到服务台报名。")
    a = draft(papers["A"], "x1", "请到南门报名。")
    receipts = [publication("/publish", payload) for payload in (b, a)]
    directory = host("/close", scope)
    lookup = [host("/lookup", {**scope, "question_id": papers[label]["question_id"]})
              for label in ("A", "B")]
    actual = {
        "submissions": [[receipt["submission_id"], receipt["outcomes"][0]["status"]]
                        for receipt in receipts],
        "feed": [[item["question_id"], item["submission_id"], item["sequence"], item["text"]]
                 for item in directory["entries"]],
        "unanswered": directory["unanswered"],
        "lookup": [item["submission_id"] for item in lookup],
    }
    expected = {
        "submissions": [["y1", "published"], ["x1", "published"]],
        "feed": [[papers["B"]["question_id"], "y1", 1, "请到服务台报名。"],
                 [papers["A"]["question_id"], "x1", 2, "请到南门报名。"]],
        "unanswered": [],
        "lookup": ["x1", "y1"],
    }
    if actual != expected:
        raise AssertionError({"expected": expected, "actual": actual})
    print("POINTWISE_SCENARIO " + json.dumps({"case_id": "ordinary-two-paper-answers", "actual": actual},
                                             ensure_ascii=False))


def main():
    with TemporaryDirectory(prefix="qinghe-paper-") as directory:
        desks = Desks(Path(directory))
        try:
            desks.restart()
            run_v1(lambda path, data: request_json(desks.desk, path, data),
                   lambda path, data: request_json(desks.relay_port, path, data))
        finally:
            desks.close()


if __name__ == "__main__":
    main()
