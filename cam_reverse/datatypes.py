"""Protocol command constants. Port of ``datatypes.ts``.

Two distinct namespaces, do not conflate them:
  * ``Commands``        -- outer UDP packet type (0xf1xx)
  * ``ControlCommands`` -- inner command carried inside a Drw control payload
"""
from __future__ import annotations

# Outer UDP packet types.
Commands = {
    "Close": 0xF1F0,
    "LanSearchExt": 0xF132,
    "LanSearch": 0xF130,
    "P2PAlive": 0xF1E0,
    "P2PAliveAck": 0xF1E1,
    "Hello": 0xF100,
    "P2pRdy": 0xF142,
    "P2pReq": 0xF120,
    "LstReq": 0xF167,
    "DrwAck": 0xF1D1,
    "Drw": 0xF1D0,
    # From CSession_CtrlPkt_Proc, incomplete
    "PunchTo": 0xF140,
    "PunchPkt": 0xF141,
    "HelloAck": 0xF101,
    "RlyTo": 0xF102,
    "DevLgnAck": 0xF111,
    "P2PReqAck": 0xF121,
    "ListenReqAck": 0xF169,
    "RlyHelloAck": 0xF170,  # always
    "RlyHelloAck2": 0xF171,  # if len > 1 ??
}

CommandsByValue = {v: k for k, v in Commands.items()}

DrwStart = 0x0A11

# Inner command inside a Drw control payload.
ControlCommands = {
    "ConnectUser": 0x2010,
    "ConnectUserAck": 0x2011,
    "DevStatus": 0x0810,  # CMD_SYSTEM_STATUS_GET
    "DevStatusAck": 0x0811,
    "WifiSettingsSet": 0x0160,  # CMD_NET_WIFISETTING_SET
    "WifiSettings": 0x0260,  # CMD_NET_WIFISETTING_GET
    "WifiSettingsAck": 0x0261,
    "ListWifi": 0x0360,  # CMD_NET_WIFI_SCAN
    "ListWifiAck": 0x0361,
    "StartVideo": 0x1030,  # CMD_PEER_LIVEVIDEO_START
    "StartVideoAck": 0x1031,
    "StopVideo": 0x1130,  # CMD_PEER_LIVEVIDEO_STOP
    "Shutdown": 0x1010,  # CMD_SYSTEM_SHUTDOWN
    "Reboot": 0x1110,  # CMD_SYSTEM_REBOOT
    "VideoParamSet": 0x1830,  # CMD_PEER_VIDEOPARAM_SET
    "VideoParamSetAck": 0x1831,
    "VideoParamGet": 0x1930,  # CMD_PEER_VIDEOPARAM_GET
    "VideoParamGetAck": 0x1931,
    "IRToggle": 0x0A30,  # CMD_PEER_IRCUT_ONOFF (dissector 0x300a)
    "IRToggleAck": 0x0A31,
    "LightFill": 0x0B30,  # CMD_PEER_LIGHTFILL_ONOFF (dissector 0x300b)
    "LightFillAck": 0x0B31,
    "StartAudio": 0x0030,  # CMD_PEER_LIVEAUDIO_START (dissector 0x3000)
    "StartAudioAck": 0x0031,
    "StopAudio": 0x0130,  # CMD_PEER_LIVEAUDIO_STOP
    "StopAudioAck": 0x0131,
    "SdInfoGet": 0x0420,  # CMD_SD_INFO_GET (dissector 0x2004)
    "SdInfoGetAck": 0x0421,
    "SdRecPolicyGet": 0x0220,  # CMD_SD_RECPOLICY_GET
    "SdRecPolicyGetAck": 0x0221,
    "SdRecordSchGet": 0x0620,  # CMD_SD_RECORDSCH_GET
    "SdRecordSchGetAck": 0x0621,
    "SdRecordingNow": 0x0320,  # CMD_SD_RECORDING_NOW (dissector 0x2003)
    "SdRecordingNowAck": 0x0321,
    "SdRecordFileGet": 0x0520,  # CMD_SD_RECORDFILE_GET (dissector 0x2005)
    "SdRecordFileGetAck": 0x0521,
    "SdPicFileGet": 0x0920,  # CMD_SD_PICFILE_GET (dissector 0x2009)
    "SdPicFileGetAck": 0x0921,
    "PlaybackStart": 0x1230,  # CMD_PEER_PLAYBACK_START (dissector 0x3012)
    "PlaybackStartAck": 0x1231,
    "PlaybackStop": 0x1330,  # CMD_PEER_PLAYBACK_STOP (dissector 0x3013)
    "PlaybackStopAck": 0x1331,
    "DatetimeSet": 0x4010,  # CMD_SYSTEM_DATETIME_SET (dissector 0x1040)
    "DatetimeSetAck": 0x4011,
    "DatetimeGet": 0x4110,  # CMD_SYSTEM_DATETIME_GET (dissector 0x1041)
    "DatetimeGetAck": 0x4111,
    "PassthroughStringPut": 0xFF50,  # CMD_PASSTHROUGH_STRING_PUT (dissector 0x50ff)
    "OprPolicyGet": 0x3210,  # CMD_SYSTEM_OPRPOLICY_GET (dissector 0x1032)
    "OprPolicyGetAck": 0x3211,
}

ControlCommandsByValue = {v: k for k, v in ControlCommands.items()}

# Destination field per outgoing control command.
ccDest = {
    ControlCommands["ConnectUser"]: 0xFF00,
    ControlCommands["DevStatus"]: 0x0000,
    ControlCommands["StartVideo"]: 0x0000,
    ControlCommands["ListWifi"]: 0x0000,
    ControlCommands["WifiSettings"]: 0x0000,
    ControlCommands["ListWifiAck"]: 0xAA55,
    ControlCommands["ConnectUserAck"]: 0xAA55,
    ControlCommands["DevStatusAck"]: 0xAA55,
    ControlCommands["IRToggle"]: 0x0000,
    ControlCommands["LightFill"]: 0x0000,
    ControlCommands["StartAudio"]: 0x0000,
    ControlCommands["StopAudio"]: 0x0000,
    ControlCommands["SdInfoGet"]: 0x0000,
    ControlCommands["SdRecPolicyGet"]: 0x0000,
    ControlCommands["SdRecordSchGet"]: 0x0000,
    ControlCommands["OprPolicyGet"]: 0x0000,
    ControlCommands["VideoParamGet"]: 0x0000,
    ControlCommands["SdRecordingNow"]: 0x0000,
    ControlCommands["SdRecordFileGet"]: 0x0000,
    ControlCommands["SdPicFileGet"]: 0x0000,
    ControlCommands["PlaybackStart"]: 0x0000,
    ControlCommands["PlaybackStop"]: 0x0000,
    ControlCommands["DatetimeSet"]: 0x0000,
    ControlCommands["DatetimeGet"]: 0x0000,
}
