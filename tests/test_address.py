"""Reading addresses out of free text."""

import pytest

from app.address import AddressParts, looks_like_address, read_address


@pytest.mark.parametrize("text, line1, landmark, pincode, bad", [
    ("The address is wrong. It is B-17, Green Park Extension, near SBI ATM, pincode 560038",
     "B-17, Green Park Extension", "SBI ATM", "560038", False),
    ("House no is missing. Full address: Plot 9, Lane 4, Shivaji Colony, landmark Hanuman temple, 40002",
     "Plot 9, Lane 4, Shivaji Colony", "Hanuman temple", None, True),
    ("Address galat hai. Flat 302, Sector 21, SBI ATM ke paas, pincode 226010", "Flat 302, Sector 21", "SBI ATM", "226010", False),
    ("पता गलत है। House 14, 2nd Cross, SBI ATM के पास, पिनकोड ४०००२१", "House 14, 2nd Cross", "SBI ATM", "400021", False),
    ("முகவரி தவறு. B-17, Green Park, Hanuman temple அருகில், பின்கோடு 600020", "B-17, Green Park", "Hanuman temple", "600020", False),
    ("House 14, near bus stop, 400021", "House 14", "bus stop", "400021", False),
    ("Plot No. 9, MG Road, near temple, 400 021", "Plot No 9, MG Road", "temple", "400021", False),
    ("Flat 1204, Tower B, near mall, 400021, call 9876543210", "Flat 1204, Tower B", "mall", "400021", False),
    ("Sorry, 411021 hai", None, None, "411021", False),
    ("Yes, correct", None, None, None, False),
])
def test_read_address(text, line1, landmark, pincode, bad):
    assert read_address(text) == AddressParts(line1, landmark, pincode, bad)


@pytest.mark.parametrize("text, expected", [
    ("Flat 302, Shanti Apartments", True), ("my address is wrong", True), ("560038", True), ("पता नहीं", False),
    ("tomorrow evening", False), ("near the end of the day tomorrow", False),
])
def test_looks_like_address(text, expected):
    assert looks_like_address(text, read_address(text)) is expected
