"""NEPSE brokers and their TMS (online trading) addresses.

Names and numbers were matched between two public lists (hamroshare.com.np and punji.app) and every
address was opened on 2026-12-23. `False` = the usual address does not exist, so the app shows no
link and tells the user to ask the broker. NEPSE's own list is the final word: nepalstock.com.np.

NEPSE Alpha only links to these pages. It never asks for, receives or stores a TMS password.
"""
from __future__ import annotations

BROKERS: dict[int, tuple[str, bool]] = {
    1: ("Kumari Securities", True),
    3: ("Arun Securities", False),
    4: ("Opal Securities Investment", True),
    5: ("Market Securities & Exchange", True),
    6: ("Agrawal Securities", True),
    7: ("J.F. Securities", True),
    8: ("Ashutosh Brokerage & Securities (also listed as Brilliant Securities)", True),
    10: ("Pragyan Securities", False),
    11: ("Malla & Malla Stock Broking Company", True),
    13: ("Thrive Brokerage House", True),
    14: ("Nepal Stock House", False),
    16: ("Primo Securities", True),
    17: ("ABC Securities", True),
    18: ("Sagarmatha Securities", True),
    19: ("Nepal Investment And Securities Trading", True),
    20: ("Sipla Securities", True),
    21: ("Midas Stock Broking Company", True),
    22: ("Siprabi Securities", True),
    25: ("Sweta Securities", False),
    26: ("Asian Securities", True),
    28: ("Shree Krishna Securities", True),
    29: ("Trisul Securities & Investment", True),
    32: ("Premier Securities Company", True),
    33: ("Dakshinkali Investment & Securities", True),
    34: ("Vision Securities", True),
    35: ("Kohinoor Investment & Securities", True),
    36: ("Secured Securities", False),
    37: ("Swarna Laxmi Securities", True),
    38: ("Dipshikha Dhitopatra Karobar", True),
    39: ("Sumeru Securities", True),
    40: ("Creative Securities", True),
    41: ("Linch Stock Market", True),
    42: ("Sani Securities Company", True),
    43: ("South Asian Bulls", True),
    44: ("Dynamic Money Managers Securities", False),
    45: ("Imperial Securities Company", True),
    46: ("Kalika Securities", False),
    47: ("Neev Securities", True),
    48: ("Trishakti Securities", True),
    49: ("Online Securities", True),
    50: ("Cristal Kanchanjanga Securities", True),
    51: ("Oxford Securities", True),
    52: ("Sundhara Securities", True),
    53: ("Investment Management Nepal", True),
    54: ("Sewa Securities", True),
    55: ("Bhrikuti Stock Broking Company", True),
    56: ("Sri Hari Securities", True),
    57: ("Aryatara Investment & Securities", True),
    58: ("Naasa Securities", False),
    59: ("Deevyaa Securities & Stock House", True),
    61: ("Bhole Ganesh Securities", True),
    62: ("Capital Max Securities", True),
    63: ("Himalayan Brokerage Company", False),
    64: ("Sun Securities", False),
    65: ("Sharepro Securities", True),
    66: ("Miyo Securities", True),
    67: ("Property Wizard", True),
    68: ("Elite Stock House", True),
    69: ("Index Securities", True),
    70: ("Infinity Securities", True),
    71: ("Shubhakamana Securities", True),
    72: ("Hatemalo Financial Services", True),
    73: ("Money World Share Exchange", True),
    74: ("Kalash Stock Market", True),
    75: ("Mega Stock Markets (also listed as N.I.M.B. Stock Markets)", False),
    76: ("Machhapuchchhre Securities", True),
    78: ("Garima Securities", False),
    79: ("Pahi Investment", True),
    80: ("Indira Securities", True),
    81: ("Aakashbhairab Securities", True),
    82: ("N.M.B. Securities", True),
    83: ("Sanima Securities", True),
    84: ("Milky Way Share Broker Company", True),
    85: ("Capital Hub", True),
    86: ("Stoxkarts Securities", True),
    87: ("S.P.S.A. Securities", True),
    88: ("Blue Chip Securities", True),
    89: ("JBNL Securities (also listed as Global IME Securities)", True),
    90: ("Sajilo Broker", True),
    91: ("C.B.I.L. Securities (also listed as Citizens Share Broker)", True),
    92: ("Roadshow Securities", False),
    93: ("Beni Securities", True),
    94: ("K.B.L. Securities", True),
    95: ("Magnet Securities and Investment Company", True),
    96: ("Himalayan Securities", True),
    97: ("R.B.B. Securities Company", True),
    98: ("Trademow Securities", False),
    99: ("Prabhu Stock Market", True),
    100: ("Sunrise Securities", True),
    101: ("Apple Securities", True),
}


def tms_url(number: int) -> str | None:
    """Built only from a known number, so a link can never leave NEPSE's TMS domain."""
    broker = BROKERS.get(number)
    return f"https://tms{number:02d}.nepsetms.com.np/login" if broker and broker[1] else None


def broker_list() -> list[dict]:
    return [{"number": n, "name": name, "tms_url": tms_url(n)} for n, (name, _) in BROKERS.items()]
