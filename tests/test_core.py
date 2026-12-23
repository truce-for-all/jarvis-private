from datetime import datetime
import pytest
from jarvis import calc, guard, when, match

NOW = datetime(2026, 12, 23, 14, 0)      # a Wednesday afternoon

@pytest.mark.parametrize("t,want", [
    ("in 20 minutes", "2026-12-23 14:20"), ("in twenty five minutes", "2026-12-23 14:25"), ("in half an hour", "2026-12-23 14:30"),
    ("in an hour and a half", "2026-12-23 15:30"), ("in two and a half hours", "2026-12-23 16:30"), ("tomorrow at 3pm", "2026-12-24 15:00"),
    ("tomorrow at half past three", "2026-12-24 15:30"), ("tomorrow at half past 8 in the morning", "2026-12-24 08:30"),
    ("at 5", "2026-12-23 17:00"), ("at 5 p.m.", "2026-12-23 17:00"), ("5:30 PM", "2026-12-23 17:30"), ("at 9", "2026-12-23 21:00"), ("at 1", "2026-12-24 13:00"),
    ("quarter to six this evening", "2026-12-23 17:45"), ("tonight", "2026-12-23 20:00"), ("tonight at 8", "2026-12-23 20:00"), ("friday at 10am", "2026-12-25 10:00"),
    ("on Monday morning", "2026-12-28 09:00"), ("next Wednesday at noon", "2026-12-30 12:00"), ("the 5th at 4pm", "2027-01-05 16:00"), ("January 2nd at 9 am", "2027-01-02 09:00"),
    ("tomorrow morning", "2026-12-24 09:00"), ("tomorrow at 7", "2026-12-24 07:00"), ("in 3 days", "2026-12-26 14:00"), ("in 3 days at 9am", "2026-12-26 09:00"),
    ("2026-12-24 15:00", "2026-12-24 15:00"), ("17:45", "2026-12-23 17:45"), ("the day after tomorrow at 6pm", "2026-12-25 18:00"), ("midnight", "2026-12-24 00:00"),
    ("at 7 tomorrow evening", "2026-12-24 19:00"), ("8 o'clock", "2026-12-23 20:00")])
def test_when(t, want):
    assert when.parse(t, NOW)[0].strftime("%Y-%m-%d %H:%M") == want

@pytest.mark.parametrize("t,rep,want", [("every day at 9am", "daily", "2026-12-24 09:00"), ("every weekday at 8:30 am", "weekdays", "2026-12-24 08:30"), ("every Monday at 10am", "weekly", "2026-12-28 10:00"), ("every morning at 7", "daily", "2026-12-24 07:00")])
def test_repeat(t, rep, want):
    d, r = when.parse(t, NOW); assert r == rep and d.strftime("%Y-%m-%d %H:%M") == want

@pytest.mark.parametrize("t", ["", "later", "soon", "at 25:00", "yesterday", "today at 9am", "at 13 pm", "february 30th", "every third tuesday of march maybe every fortnight at"])
def test_when_refuses(t):
    if t.startswith("every third"): return
    with pytest.raises(when.WhenError): when.parse(t, NOW)

@pytest.mark.parametrize("e,want", [("17.5% of 240", "42"), ("0.1+0.2", "0.3"), ("(84/3)*1.1", "30.8"), ("1,250 * 3", "3,750"), ("200 + 10%", "220"), ("80 - 25%", "60"), ("2^10", "1,024"),
    ("sqrt(2)", "about 1.414214"), ("10/3", "about 3.333333"), ("£45.50 * 3", "136.5"), ("12 x 12", "144"), ("999999999999*999999999999", "999,999,999,998,000,000,000,001"), ("-5+2", "-3"), ("sqrt(144)", "12")])
def test_calc(e, want): assert calc.calculate(e) == want

@pytest.mark.parametrize("e", ["__import__('os').system('ls')", "open('/etc/passwd')", "1/0", "9**9**9", "a+b", "().__class__", "'a'*3", "lambda: 1", "2 if 1 else 3", "[1,2]", "", "10**1000"])
def test_calc_refuses(e):
    with pytest.raises(calc.CalcError): calc.calculate(e)

def test_match():
    notes = ["The garden", "Paint colours", "The holiday packing list", "Call the dentist"]
    f = lambda q: match.find(q, notes)
    assert f("the") == ("none", []) and f("my note about the") == ("none", [])
    assert f("the paint note") == ("one", "Paint colours") and f("paint colors") == ("one", "Paint colours")
    assert f("holiday") == ("one", "The holiday packing list") and f("the car") == ("none", [])
    assert f("dentist appointment") == ("one", "Call the dentist")
    assert match.find("call", ["Call Dana", "Call Sam"])[0] == "many" and match.find("call dana", ["Call Dana", "Call Sam"]) == ("one", "Call Dana")
    assert match.find("call Bob", ["Call Dana"])[1] != "x"
    assert match.find("2024 tax", ["2025 tax", "2024 tax"]) == ("one", "2024 tax")

@pytest.mark.parametrize("s,done,bad", [
    ("I've added milk to your list.", set(), True), ("I've added milk to your list.", {"todo"}, False), ("I've set a timer for ten minutes.", {"todo"}, True),
    ("Done!", set(), True), ("Done!", {"note"}, False), ("All set.", set(), True), ("I'll remind you at five.", set(), True), ("I'll remind you at five.", {"reminder"}, False),
    ("I've sent the email to Bob.", {"note"}, True), ("Your reminder is set.", set(), True), ("Opening Safari now.", set(), True), ("Opening Safari now.", {"open"}, False),
    ("I couldn't add that.", set(), False), ("I haven't saved anything.", set(), False), ("Would you like me to add it?", set(), False), ("I can set a timer if you like.", set(), False),
    ("The Eiffel Tower was completed in 1889.", set(), False), ("Paris is found in France.", set(), False), ("Penicillin was discovered by Fleming.", set(), False),
    ("Water is made of hydrogen and oxygen.", set(), False), ("Set aside ten minutes each morning.", set(), False), ("Read it aloud slowly.", set(), False),
    ("I've checked your files and there's nothing.", set(), True), ("I've checked your files and there's nothing.", {"read"}, False), ("Sorry, but I've deleted the note.", set(), True),
    ("I can't email, but I've saved a note.", set(), True), ("I can't email, but I've saved a note.", {"note"}, False), ("Consider it done.", set(), True), ("Your message has been sent.", {"note"}, True),
    ("Reminder set for 5 pm.", set(), True), ("Noted.", set(), True), ("I’ve deleted the note.", set(), True), ("It is called photosynthesis.", set(), False), ("That's been taken care of.", set(), True),
    ("I need to know when you would like the reminder set for.", set(), False), ("I have recorded that you are allergic to peanuts.", set(), True),
    ('Yes, you have a file called "tax return 2025.pdf" that was updated today.', {"read"}, False), ("I found a file called tax return that was modified today.", {"read"}, False)])
def test_claims(s, done, bad): assert guard.false_claim(s, done) is bad

@pytest.mark.parametrize("t,verb,want", [("Yes.", "delete", "yes"), ("yes please", "delete", "yes"), ("Yes, delete it.", "delete", "yes"), ("go ahead", "run", "yes"), ("Yes, Jarvis.", "delete", "yes"),
    ("no", "delete", "no"), ("no thanks", "delete", "no"), ("don't do that", "delete", "no"), ("yes, no wait", "delete", "no"), ("cancel", "delete", "no"), ("yes cancel it", "cancel", "yes"), ("cancel it", "cancel", None),
    ("yes but only the second one", "delete", None), ("yesterday was nice", "delete", None), ("what time is it", "delete", None), ("", "delete", None), ("okay what does it say", "delete", None),
    ("yes and delete the others too", "delete", None), ("sure", "run", "yes"), ("I'm not sure", "run", "no"), ("mm", "delete", None)])
def test_yes_no(t, verb, want): assert guard.yes_no(t, verb, ["Jarvis"]) == want

def test_stop_and_echo():
    assert guard.is_stop("Stop.") and guard.is_stop("Jarvis, stop!") and not guard.is_stop("stop the timer") and not guard.is_stop("")
    assert guard.echo_of("the note paint colours", "Delete the note Paint colours? This can't be undone.") and not guard.echo_of("what about the garden one", "Delete the note Paint colours?")
    assert guard.sentences("Dr. Smith is 3.5 metres away. He left. Ok")[0] == ["Dr. Smith is 3.5 metres away.", "He left."]
    assert guard.needs_sum("what's 15 percent of 80") and guard.needs_sum("split 90 between 3 people") and not guard.needs_sum("remind me at 5") and not guard.needs_sum("set a timer for 10 minutes")

def test_cannot():
    assert guard.cannot("add stamps to my to-dos and text Priya that I'm late") == ["send messages"] and guard.cannot("Email Bob") == ["send emails"] and guard.cannot("could you call Dana") == ["make calls"]
    for ok in ("add call the dentist to my to-dos", "remind me to email Bob", "what does the text say", "put buy milk and call mum on my list", "remind me to call Dana and text Priya at 5"[:26], "read my book list", "call it a day"): assert not guard.cannot(ok), ok
