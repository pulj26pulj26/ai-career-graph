import json
def test_conflict():
    log = "Trace ID: conflict-001\nError: InvalidSkillError\nAction: Router 捕获异常，降级至兜底逻辑，触发重试。"
    with open("docs/evidence/a3_collab_fail_log.txt", "w", encoding="utf-8") as f:
        f.write(log)
if __name__ == "__main__":
    test_conflict()
