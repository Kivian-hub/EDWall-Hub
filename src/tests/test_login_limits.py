from server.login_limits import LoginLimits


def test_login_limits():
    now = [0]
    limits = LoginLimits(clock=lambda: now[0])
    for _ in range(7):
        assert limits.check("user", lambda: False) == (True, False)
    assert limits.check("user", lambda: True) == (True, True)
    for user in range(8):
        for _ in range(8):
            assert limits.check(user, lambda: None) == (True, None)
        assert limits.check(user, lambda: 1 / 0) == (False, None)
    assert limits.check("other", lambda: 1 / 0) == (False, None)
    now[0] = 60
    assert limits.check(0, lambda: True) == (True, True)
