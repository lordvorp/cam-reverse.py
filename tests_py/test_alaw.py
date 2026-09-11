from cam_reverse.alaw import alaw_to_pcm16, ALAW_TABLE


def test_table_length():
    assert len(ALAW_TABLE) == 256


def test_silence_byte_decodes_near_zero():
    # A-law 0xD5 is a common near-zero code in this table family
    pcm = alaw_to_pcm16(bytes([0xD5]))
    assert len(pcm) == 2
    sample = int.from_bytes(pcm, "little", signed=True)
    assert abs(sample) < 100


def test_known_table_endpoints():
    assert ALAW_TABLE[0] == -5504
    assert ALAW_TABLE[255] == 848
