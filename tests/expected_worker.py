"""Stock reference with the corrected SRAM end and native IRQ vector."""
def corrected(stock):
    assert stock[0xbf0:0xbf2] == bytes.fromhex("231c")
    out = bytearray(stock)
    out[0xbf0:0xbf2] = bytes.fromhex("1319")
    assert out[0xc3c:0xc42] == bytes.fromhex("802d00d8221c")
    out[0xc3e:0xc40] = bytes.fromhex("c046")
    start = 0x4000 + int.from_bytes(stock[48:52], "little") % 0x4000
    for i in range(start, start + int.from_bytes(stock[60:64], "little"), 4):
        if out[i:i+4] == bytes.fromhex("48ca7f02"):
            out[i:i+4] = bytes.fromhex("fcff8003")
    return bytes(out)
