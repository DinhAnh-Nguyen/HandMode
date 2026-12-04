from handmode.actions.fake_input import FakeInput
from handmode.core.contracts import InputBackend


def test_fake_input_records_calls():
    fake: InputBackend = FakeInput()
    fake.move_cursor(10, 20)
    fake.mouse_down()
    fake.mouse_up()
    fake.scroll(-120)
    fake.keys("ctrl+w")
    assert fake.calls == [
        ("move_cursor", (10, 20)),
        ("mouse_down", ("left",)),
        ("mouse_up", ("left",)),
        ("scroll", (-120, 0)),
        ("keys", ("ctrl+w",)),
    ]
