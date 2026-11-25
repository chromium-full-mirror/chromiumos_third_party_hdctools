# Copyright 2026 The ChromiumOS Authors
# Use of this source code is governed by a BSD-style license that can be
# found in the LICENSE file.

# generates coolum_rev0

revs= [0]
inas= [
    # drvname      slv        name                nom     sense  mux   is_calib
    # ---- U6301
    ("pac1934", "0x10:0", "pp3300_ucam_x", 3.300, 0.005, "rem", True),#R4447
    ("pac1934", "0x10:1", "pp3300_s5", 3.300, 0.002, "rem", True),#PRS1102
    ("pac1934", "0x10:2", "pp1800_z1", 1.800, 0.01, "rem", True),#PRS6802
    # ---- U6302
    ("pac1934", "0x11:0", "ppvar_sys_vccgt", 0.0, 0.005, "rem", True),#PRS80008
    ("pac1934", "0x11:1", "pp5000_fan2_x", 5.000, 0.005, "rem", True),#R8806
    ("pac1934", "0x11:2", "pp3300_soc_s5", 3.300, 0.005, "rem", True),#R1677/R1678
    ("pac1934", "0x11:3", "pp1065_mem", 1.065, 0.002, "rem", True),#PRS1700
    # ---- U6303
    ("pac1934", "0x12:0", "pp3300_tchscr_x", 3.300, 0.02, "rem", True),#R4425
    ("pac1934", "0x12:1", "pp1250_soc_s5", 1.250, 0.002, "rem", True),#PRS1502
    ("pac1934", "0x12:3", "pp3300_pd_z1", 3.300, 0.01, "rem", True),#RS6601
    # ---- U6304
    ("pac1934", "0x13:1", "pp5000_pd_s5", 5.000, 0.005, "rem", True),#RS6602/RS6603
    ("pac1934", "0x13:2", "pp0770_soc_s3", 0.770, 0.002, "rem", True),#PRS8801
    ("pac1934", "0x13:3", "ppvar_vbus_in", 8.800, 0.01, "rem", True),#PR1005
    # ---- U6305
    ("pac1934", "0x14:0", "pp3300_ssd_s5", 3.300, 0.00333, "rem", True),#R5407/R5408/R5426
    ("pac1934", "0x14:1", "ppvar_bat", 8.800, 0.005, "rem", True),#PR1006
    ("pac1934", "0x14:2", "ppvar_sys_vccsa", 0.0, 0.005, "rem", True),#PRS80009
    ("pac1934", "0x14:3", "pp5000_s5_sys", 5.000, 0.002, "rem", True),#PRS1201
    # ---- U6307
    ("pac1934", "0x15:0", "ppvar_sys_oled", 0.0, 0.002, "rem", True),#PRS1918
    ("pac1934", "0x15:1", "pp3300_gsc_z1", 3.300, 0.010, "rem", True),#RS2501
    ("pac1934", "0x15:2", "pp1800_gsc_z1", 1.800, 0.010, "rem", True),#RS2500
    ("pac1934", "0x15:3", "pp1800_s5", 1.800, 0.002, "rem", True),#PRS1302
    # ---- U6308
    ("pac1934", "0x16:0", "pp3300_edp_x", 3.300, 0.010, "rem", True),#R4442
    ("pac1934", "0x16:1", "pp3300_ec_z1", 3.300, 0.010, "rem", True),#R4315
    ("pac1934", "0x16:2", "pp5000_fan1_x", 5.000, 0.005, "rem", True),#R8524
    ("pac1934", "0x16:3", "pp1800_ec_z1", 1.800, 0.010, "rem", True),#R4324
    # ---- U6316
    ("pac1934", "0x17:0", "pp5000_codec_s5", 5.000, 0.01, "rem", True),#R4940
    ("pac1934", "0x17:1", "pp1800_codec_s5", 1.800, 0.01, "rem", True),#R4941
    ("pac1934", "0x17:2", "pp3300_wlan_s5", 3.300, 0.005, "rem", True),#R5937/R5938
    ("pac1934", "0x17:3", "pp3300_z1", 3.300, 0.01, "rem", True),#PRS6801
    # ---- U6313
    ("pac1934", "0x18:0", "pp3300_usb_a1_s5", 3.300, 0.005, "rem", True),#R8802
    ("pac1934", "0x18:1", "pp3300_z5", 3.300, 0.01, "rem", True),#PRS6804
    ("pac1934", "0x18:2", "pp1800_mem", 1.800, 0.002, "rem", True),#PRS1702
    ("pac1934", "0x18:3", "pp0520_mem_s3", 0.520, 0.002, "rem", True),#PRS1704
    # ---- U6314
    ("pac1934", "0x19:0", "ppvar_sys_pcore", 8.8, 0.002, "rem", True),#PRS80007
    ("pac1934", "0x19:1", "pp0770_soc_s5", 0.770, 0.002, "rem", True),#PRS8201
    ("pac1934", "0x19:2", "pp1800_soc_s5", 1.800, 0.005, "rem", True),#R1604
    ("pac1934", "0x19:3", "ppvar_sys_lp_ecore", 8.8, 0.005, "rem", True),#PRS80010
    # ---- U6315
    ("pac1934", "0x1a:0", "pp1500_rtc_z5", 1.500, 0.01, "rem", True),#PRS9201
    ("pac1934", "0x1a:1", "pp3300_tchpad", 3.300, 0.02, "rem", True),#R8407
    ("pac1934", "0x1a:3", "pp5000_s5_kb_bl", 5.000, 0.02, "rem", True),#R8401
]
