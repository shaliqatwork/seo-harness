from harness import ga4


def test_summarize_warns_without_page_view():
    ch = [{"sessionDefaultChannelGroup": "Organic Search", "totalUsers": 300, "sessions": 400},
          {"sessionDefaultChannelGroup": "Direct", "totalUsers": 100, "sessions": 120}]
    ev = [{"eventName": "sign_up", "eventCount": 7}]
    s = ga4.summarize(ch, ev, "sign_up")
    assert s["organic_users"] == 300 and s["all_users"] == 400 and s["signups"] == 7
    assert s["warnings"]


def test_skipped_without_property(cfg):
    assert ga4.pull(cfg)["skipped"]
