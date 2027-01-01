# Copyright 2008-2025 pydicom authors. See LICENSE file for details.
"""Test suite for util functions"""

import copy
from contextlib import contextmanager
from io import BytesIO
import os

import pytest

from pydicom import config, dcmread, Dataset, Sequence
from pydicom import filereader
from pydicom._private_dict import private_dictionaries
from pydicom.data import get_testdata_file
from pydicom.dataelem import DataElement
from pydicom.tag import Tag
from pydicom.uid import (
    ImplicitVRLittleEndian,
    ExplicitVRBigEndian,
    ExplicitVRLittleEndian,
)
from pydicom.util import fixer
from pydicom.util import hexutil
from pydicom.util.codify import (
    camel_to_underscore,
    tag_repr,
    default_name_filter,
    code_imports,
    code_dataelem,
    code_dataset,
    main as codify_main,
    code_file_from_dataset,
)
from pydicom.util.dump import (
    print_character,
    filedump,
    datadump,
    hexdump,
    pretty_print,
)
from pydicom.util.hexutil import hex2bytes, bytes2hex
from pydicom.util.leanread import dicomfile
from ._write_stds import impl_LE_deflen_std_hex

have_numpy = True
try:
    import numpy as np
except ImportError:
    have_numpy = False


# For Python >=3.11, this can be imported from contextlib
@contextmanager
def chdir(new_dir):

    old_dir = os.getcwd()
    try:
        os.chdir(new_dir)
        yield
    finally:
        os.chdir(old_dir)


class TestCodify:
    """Test the utils.codify module"""

    def test_camel_to_underscore(self):
        """Test utils.codify.camel_to_underscore"""
        input_str = ["TheNameToConvert", "Some12Variable_Name"]
        output_str = ["the_name_to_convert", "some12_variable__name"]
        for in_str, out_str in zip(input_str, output_str):
            assert out_str == camel_to_underscore(in_str)

    def test_tag_repr(self):
        """Test utils.codify.tag_repr"""
        input_tag = [0x00000000, 0x00100010, 0x7FE00010, 0x11110001]
        output_str = [
            "(0x0000, 0x0000)",
            "(0x0010, 0x0010)",
            "(0x7FE0, 0x0010)",
            "(0x1111, 0x0001)",
        ]
        for tag, out_str in zip(input_tag, output_str):
            assert out_str == tag_repr(Tag(tag))

    def test_default_name_filter(self):
        """Test utils.codify.default_name_filter"""
        input_keyword = ["ControlPointSet", "ReferenceDataSet", "FractionGroupThing"]
        output_str = ["cp_set", "ref_data_set", "frxn_gp_thing"]
        for in_str, out_str in zip(input_keyword, output_str):
            assert out_str == default_name_filter(in_str)

    def test_code_imports(self):
        """Test utils.codify.code_imports"""
        out = ["import pydicom"]
        out.append("from pydicom.dataset import Dataset, FileMetaDataset")
        out.append("from pydicom.sequence import Sequence")
        assert "\n".join(out) == code_imports()

    def test_code_dataelem_standard(self):
        """Test utils.codify.code_dataelem for standard element"""
        # Element keyword in data dictionary
        input_elem = [
            DataElement(0x00100010, "PN", "CITIZEN"),
            DataElement(0x0008010C, "UI", "1.1.2.3.4.5"),
            DataElement(0x00080301, "US", 1200),
        ]
        out_str = [
            "ds.PatientName = 'CITIZEN'",
            "ds.CodingSchemeUID = '1.1.2.3.4.5'",
            "ds.PrivateGroupReference = 1200",
        ]
        for elem, out in zip(input_elem, out_str):
            assert out == code_dataelem(elem)

    @pytest.mark.parametrize(
        "tag, vr, value",
        [
            (0x00080202, "OB", b"12"),
            (0x00180061, "DS", "1.5"),
            (0x00189445, "OB", b"12"),
            (0x00280020, "OB", b"12"),
            (0x04000315, "FL", 1.5),
            (0x300A0135, "OB", b"12"),
            (0x300A0782, "US", 42),
        ],
    )
    def test_code_dataelem_without_keyword(self, tag, vr, value):
        elem = DataElement(tag, vr, value)
        ds = Dataset()
        exec(code_dataelem(elem), {"ds": ds})
        assert len(ds) == 1
        assert ds[tag] == elem

    def test_code_dataelem_exclude_size(self):
        """Test utils.codify.code_dataelem exclude_size param"""
        input_elem = [
            DataElement(0x00100010, "OB", b"CITIZEN"),
            DataElement(0x0008010C, "UI", "1.1"),
            DataElement(0x00200011, "IS", 3),
        ]
        # Fails
        # DataElement(0x00080301, 'US', 1200)]
        out_str = [
            "ds.PatientName = # XXX Array of 7 bytes excluded",
            "ds.CodingSchemeUID = '1.1'",
            "ds.SeriesNumber = '3'",
        ]
        # Fails
        # "ds.PrivateGroupReference = 1200"]
        for elem, out in zip(input_elem, out_str):
            assert out == code_dataelem(elem, exclude_size=4)

    def test_code_dataelem_private(self):
        """Test utils.codify.code_dataelem"""
        # Element keyword not in data dictionary
        input_elem = [
            DataElement(0x00111010, "PN", "CITIZEN"),
            DataElement(0x0081010C, "UI", "1.1.2.3.4.5"),
            DataElement(0x11110301, "US", 1200),
        ]
        out_str = [
            "ds.add_new((0x0011, 0x1010), 'PN', 'CITIZEN')",
            "ds.add_new((0x0081, 0x010C), 'UI', '1.1.2.3.4.5')",
            "ds.add_new((0x1111, 0x0301), 'US', 1200)",
        ]
        for elem, out in zip(input_elem, out_str):
            assert out == code_dataelem(elem)

    def test_code_dataelem_sequence(self):
        """Test utils.codify.code_dataelem"""
        # ControlPointSequence
        elem = DataElement(0x300A0111, "SQ", [])
        out = "\n# Control Point Sequence\n"
        out += "cp_sequence = Sequence()\n"
        out += "ds.ControlPointSequence = cp_sequence"
        assert out == code_dataelem(elem)

    def test_code_sequence(self):
        """Test utils.codify.code_dataelem"""
        # ControlPointSequence
        elem = DataElement(0x300A0111, "SQ", [])
        elem.value.append(Dataset())
        elem.value[0].PatientID = "1234"
        out = (
            "\n"
            "# Control Point Sequence\n"
            "cp_sequence = Sequence()\n"
            "ds.ControlPointSequence = cp_sequence\n"
            "\n"
            "# Control Point Sequence: Control Point 1\n"
            "cp1 = Dataset()\n"
            "cp_sequence.append(cp1)\n"
            "cp1.PatientID = '1234'"
        )

        assert out == code_dataelem(elem)

    def test_codify_recurring_keyword(self):
        """Test utils.codify.code_dataset with same keyword nested"""
        # Create fake Dataset with repeated DICOM keyword nested
        # (0040,A730)  Content Sequence  1 item(s) ----
        #    (0040,A040) Value Type                          CS: 'CODE'
        #    (0040,A730)  Content Sequence  1 item(s) ----
        #       (0040,A040) Value Type                          CS: 'CODE'

        ds = Dataset()
        ds.ContentSequence = seq1 = Sequence()
        seq1.append(Dataset())
        seq1[0].ValueType = "CODE"
        seq1[0].ContentSequence = seq2 = Sequence()
        seq2.append(Dataset())
        seq2[0].ValueType = "CODE_1"
        ds_code = code_dataset(ds)

        # normal 1st use of var name
        assert "content1.ValueType = 'CODE'" in ds_code

        # Nested item of same name should have subscript
        assert "content1_1.ValueType = 'CODE_1'" in ds_code

    def test_code_file(self, capsys):
        """Test utils.codify.code_file"""
        filename = get_testdata_file("rtplan.dcm")
        args = [filename]
        codify_main(100, args)
        out, err = capsys.readouterr()
        assert r"rtplan_from_codify.dcm" in out

    def test_code_file_save_as(self, capsys):
        """Test utils.codify.code_file"""
        filename = get_testdata_file("rtplan.dcm")
        args = ["--save-as", r"c:\temp\testout.dcm", filename]
        codify_main(100, args)
        out, err = capsys.readouterr()
        assert r"c:\temp\testout.dcm" in out

    def test_code_file_deflated(self, capsys):
        """Test utils.codify.code_file with a deflated dataset"""
        filename = get_testdata_file("image_dfl.dcm")
        args = [filename]
        codify_main(100, args)
        out, err = capsys.readouterr()
        assert r"image_dfl_from_codify.dcm" in out

    def test_code_relative_filename(self, capsys):
        """Test utils.codify.code_file with a relative path that doesn't exist"""
        # regression test for #1865
        args = ["XXxUN_sequenceXX.dcm"]  # file that doesn't exist
        with pytest.raises(SystemExit):
            codify_main(100, args)

    def test_code_dataelem_at(self):
        """Test utils.codify.code_dataelem"""
        elem = DataElement(0x00000901, "AT", (0x1234, 0x5678))
        out = "ds.OffendingElement = (0x1234, 0x5678)"
        assert out == code_dataelem(elem)

    def test_code_dataelem_at_multi_value(self):
        """Test utils.codify.code_dataelem with multi-valued AT"""
        elem = DataElement(0x00280009, "AT", [0x00540010, 0x00540020])
        out = "ds.FrameIncrementPointer = [(0x0054, 0x0010), (0x0054, 0x0020)]"
        assert out == code_dataelem(elem)

    def test_code_dataelem_at_empty(self):
        """Test utils.codify.code_dataelem with empty AT"""
        elem = DataElement(0x00280009, "AT", None)
        assert "ds.FrameIncrementPointer = None" == code_dataelem(elem)
        elem = DataElement(0x00280009, "AT", [])
        assert "ds.FrameIncrementPointer = []" == code_dataelem(elem)

    def test_code_dataelem_multi_value(self):
        """Test utils.codify.code_dataelem with multi-valued elements"""
        input_elem = [
            DataElement(0x00101001, "PN", ["Doe^John", "Roe^Jane"]),
            DataElement(0x00080008, "CS", ["ORIGINAL", "PRIMARY"]),
            DataElement(0x00280030, "DS", ["0.5", "0.25"]),
            DataElement(0x00181310, "US", [0, 256, 256, 0]),
            DataElement(0x00101001, "PN", []),
            DataElement(0x00080008, "CS", []),
        ]
        out_str = [
            "ds.OtherPatientNames = ['Doe^John', 'Roe^Jane']",
            "ds.ImageType = ['ORIGINAL', 'PRIMARY']",
            "ds.PixelSpacing = [0.5, 0.25]",
            "ds.AcquisitionMatrix = [0, 256, 256, 0]",
            "ds.OtherPatientNames = []",
            "ds.ImageType = []",
        ]
        for elem, out in zip(input_elem, out_str):
            assert out == code_dataelem(elem)

    def test_code_dataelem_exclude_size_empty(self):
        """Test utils.codify.code_dataelem exclude_size with empty values"""
        elem = DataElement(0x00640009, "OF", None)
        assert "ds.VectorGridData = None" == code_dataelem(elem, exclude_size=4)
        elem = DataElement(0x7FE00010, "OB", b"")
        assert "ds.PixelData = b''" == code_dataelem(elem, exclude_size=4)

    def test_code_file_multi_value_at(self, capsys):
        """Test utils.codify.code_file with multi-valued AT element"""
        filename = get_testdata_file("JPGExtended.dcm")
        codify_main(100, [filename])
        out, err = capsys.readouterr()
        assert "ds.FrameIncrementPointer = [(0x0054, 0x0010), (0x0054, 0x0020)]" in out

    def test_code_file_empty_values(self, capsys):
        """Test utils.codify.code_file with empty binary element values"""
        filename = get_testdata_file("reportsi_with_empty_number_tags.dcm")
        codify_main(100, [filename])
        out, err = capsys.readouterr()
        assert ".VectorGridData = None" in out

    def test_code_file_outfile(self, tmp_path, capsys):
        """Test utils.codify.code_file writing to an output file"""
        outfile = tmp_path / "out.py"
        codify_main(100, [get_testdata_file("rtplan.dcm"), os.fspath(outfile)])
        assert "rtplan_from_codify.dcm" in outfile.read_text(encoding="utf-8")
        out, err = capsys.readouterr()
        assert f"Writing code to file '{outfile}'" in out

    def test_code_file_outfile_kept_on_error(self, tmp_path):
        """Test an existing output file is unchanged if codify fails"""
        outfile = tmp_path / "keep.py"
        outfile.write_text("keep me", encoding="utf-8")
        args = ["pydicom::CT_small.dcm::PatientName", os.fspath(outfile)]
        with pytest.raises(NotImplementedError):
            codify_main(100, args)
        assert outfile.read_text(encoding="utf-8") == "keep me"

    @pytest.mark.parametrize("outfile", [[], ["-"]])
    def test_code_file_stdout(self, outfile, tmp_path, capsys):
        """Test utils.codify.code_file writing to stdout"""
        with chdir(tmp_path):
            codify_main(100, [get_testdata_file("rtplan.dcm"), *outfile])
        out, err = capsys.readouterr()
        assert "rtplan_from_codify.dcm" in out
        assert "Writing code to file" not in out
        assert list(tmp_path.iterdir()) == []

    def test_code_file_bad_outfile(self, tmp_path, capsys):
        """Test utils.codify.code_file with an output file that can't be opened"""
        outfile = tmp_path / "missing" / "out.py"
        with pytest.raises(SystemExit) as exc:
            codify_main(100, [get_testdata_file("rtplan.dcm"), os.fspath(outfile)])
        # A string exit code is printed to stderr and gives exit status 1
        assert isinstance(exc.value.code, str)
        assert exc.value.code.startswith(f"error: can't open '{outfile}'")
        assert not outfile.parent.exists()
        # The message is printed before trying to write
        out, err = capsys.readouterr()
        assert f"Writing code to file '{outfile}'" in out

    def test_code_file_outfile_closed(self, tmp_path, monkeypatch):
        """Test the output file is closed after writing to it"""
        opened = []

        def spy_open(*args, **kwargs):
            opened.append(open(*args, **kwargs))
            return opened[-1]

        monkeypatch.setattr("pydicom.util.codify.open", spy_open, raising=False)
        outfile = os.fspath(tmp_path / "out.py")
        codify_main(100, [get_testdata_file("rtplan.dcm"), outfile])
        assert [f.name for f in opened] == [outfile]
        assert opened[0].closed


class TestDump:
    """Test the utils.dump module"""

    def test_print_character(self):
        """Test utils.dump.print_character"""
        assert print_character(0x30) == "0"
        assert print_character(0x31) == "1"
        assert print_character(0x39) == "9"
        assert print_character(0x41) == "A"
        assert print_character(0x5A) == "Z"
        assert print_character(0x61) == "a"
        assert print_character(0x7A) == "z"
        assert print_character(0x00) == "."

    def test_filedump(self):
        """Test utils.dump.filedump"""
        p = get_testdata_file("CT_small.dcm")
        s = filedump(p, start_address=500, stop_address=1000)

        assert (
            "000  49 49 2A 00 54 18 08 00 00 00 00 00 00 00 00 00  II*.T..........."
        ) not in s
        assert (
            "1F4  2E 31 2E 31 2E 31 2E 31 2E 32 30 30 34 30 31 31  .1.1.1.1.2004011"
        ) in s

    def test_datadump(self):
        """Test utils.dump.datadump"""
        p = get_testdata_file("CT_small.dcm")
        with open(p, "rb") as f:
            s = datadump(f.read(), 500, 1000)

        assert (
            "1F4  2E 31 2E 31 2E 31 2E 31 2E 32 30 30 34 30 31 31  .1.1.1.1.2004011"
        ) in s

    def test_hexdump(self):
        """Test utils.dump.hexdump"""
        # Default
        p = get_testdata_file("CT_small.dcm")
        with open(p, "rb") as f:
            s = hexdump(f)

        assert (
            "0000  49 49 2A 00 54 18 08 00 00 00 00 00 00 00 00 00  II*.T..........."
        ) in s
        assert (
            "0170  41 4C 5C 50 52 49 4D 41 52 59 5C 41 58 49 41 4C  AL.PRIMARY.AXIAL"
        ) in s
        assert ("9920  08 00 00 00 00 00                                ......") in s

        # `stop_address` parameter
        with open(p, "rb") as f:
            s = hexdump(f, stop_address=1000)

        assert (
            "000  49 49 2A 00 54 18 08 00 00 00 00 00 00 00 00 00  II*.T..........."
        ) in s
        assert (
            "170  41 4C 5C 50 52 49 4D 41 52 59 5C 41 58 49 41 4C  AL.PRIMARY.AXIAL"
        ) in s
        assert (
            "9920  08 00 00 00 00 00                                ......"
        ) not in s

        # `show_address` parameter
        with open(p, "rb") as f:
            s = hexdump(f, show_address=False, stop_address=1000)

        assert (
            "49 49 2A 00 54 18 08 00 00 00 00 00 00 00 00 00  II*.T..........."
        ) in s
        assert (
            "000  49 49 2A 00 54 18 08 00 00 00 00 00 00 00 00 00  II*.T..........."
        ) not in s

        # `start_address` parameter
        with open(p, "rb") as f:
            s = hexdump(f, start_address=500, stop_address=1000)

        assert (
            "000  49 49 2A 00 54 18 08 00 00 00 00 00 00 00 00 00  II*.T..........."
        ) not in s
        assert (
            "1F4  2E 31 2E 31 2E 31 2E 31 2E 32 30 30 34 30 31 31  .1.1.1.1.2004011"
        ) in s

    def test_pretty_print(self, capsys):
        """Test utils.dump.pretty_print"""
        ds = get_testdata_file("CT_small.dcm", read=True)
        pretty_print(ds)

        s = capsys.readouterr().out
        assert ("(0008,0005) Specific Character Set              CS: 'ISO_IR 100'") in s
        assert ("(0010,1002) Other Patient IDs Sequence -- 2 item(s)") in s
        assert ("  (0010,0022) Type of Patient ID                  CS: 'TEXT'") in s
        assert (
            "(FFFC,FFFC) Data Set Trailing Padding           OB: Array of 126 elements"
        ) in s


class TestHexUtil:
    """Test the utils.hexutil module"""

    def test_hex_to_bytes(self):
        """Test utils.hexutil.hex2bytes"""
        hexstring = "00 01 02 03 04 05 06 07 08 09 0A 0B 0C 0D 0E 0F"
        bytestring = b"\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c\x0d\x0e\x0f"
        assert hex2bytes(hexstring) == bytestring

        hexstring = "00 10 20 30 40 50 60 70 80 90 A0 B0 C0 D0 E0 F0"
        bytestring = b"\x00\x10\x20\x30\x40\x50\x60\x70\x80\x90\xa0\xb0\xc0\xd0\xe0\xf0"
        assert hex2bytes(hexstring) == bytestring

        hexstring = b"00 01 02 03 04 05 06 07 08 09 0A 0B 0C 0D 0E 0F"
        bytestring = b"\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c\x0d\x0e\x0f"
        assert hex2bytes(hexstring) == bytestring

        with pytest.raises(TypeError):
            hex2bytes(0x1234)

    def test_bytes_to_hex(self):
        """Test utils.hexutil.hex2bytes"""
        hexstring = "00 01 02 03 04 05 06 07 08 09 0a 0b 0c 0d 0e 0f"
        bytestring = b"\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c\x0d\x0e\x0f"
        assert bytes2hex(bytestring) == hexstring

        hexstring = "00 10 20 30 40 50 60 70 80 90 a0 b0 c0 d0 e0 f0"
        bytestring = b"\x00\x10\x20\x30\x40\x50\x60\x70\x80\x90\xa0\xb0\xc0\xd0\xe0\xf0"
        assert bytes2hex(bytestring) == hexstring


class TestDataElementCallbackTests:
    def setup_method(self):
        # Set up a dataset with commas in one item instead of backslash
        ds_bytes = hexutil.hex2bytes(impl_LE_deflen_std_hex)
        # Change "2\4\8\16" to "2,4,8,16"
        ds_bytes = ds_bytes.replace(
            b"\x32\x5c\x34\x5c\x38\x5c\x31\x36", b"\x32\x2c\x34\x2c\x38\x2c\x31\x36"
        )
        self.ds_bytes = ds_bytes

        self.bytesio = BytesIO(ds_bytes)

    def teardown_method(self):
        config.reset_data_element_callback()

    def test_bad_separator(self, enforce_valid_values):
        """Ensure that unchanged bad separator does raise an error..."""
        ds = filereader.read_dataset(
            self.bytesio, is_little_endian=True, is_implicit_VR=True
        )
        contour = ds.ROIContourSequence[0].ContourSequence[0]
        with pytest.raises(ValueError):
            getattr(contour, "ContourData")

    def test_impl_vr_comma(self):
        """util.fix_separator: Able to replace comma in Implicit VR dataset.."""
        fixer.fix_separator(b",", for_VRs=["DS", "IS"], process_unknown_VRs=False)
        ds = filereader.read_dataset(
            self.bytesio, is_little_endian=True, is_implicit_VR=True
        )
        got = ds.ROIContourSequence[0].ContourSequence[0].ContourData
        expected = [2.0, 4.0, 8.0, 16.0]
        if have_numpy and config.use_DS_numpy:
            assert np.allclose(expected, got)
        else:
            assert expected == got

    def test_null_value_for_fixed_vr(self):
        # Wipe first Contour Data, mark as length 0
        null_ds_bytes = self.ds_bytes.replace(b"\x08\x00\x00\x00", b"\x00\x00\x00\x00")
        contour_data = b"\x32\x2c\x34\x2c\x38\x2c\x31\x36"
        null_ds_bytes = null_ds_bytes.replace(contour_data, b"")
        fixer.fix_separator(b",", for_VRs=["DS", "IS"], process_unknown_VRs=False)
        ds = filereader.read_dataset(
            BytesIO(null_ds_bytes), is_little_endian=True, is_implicit_VR=True
        )

        assert ds.ROIContourSequence[0].ContourSequence[0].ContourData is None

    def test_space_delimiter(self):
        # Change "32\64\128\196" to "32 64 128 196", keeping the trailing space
        existing = b"\x33\x32\x5c\x36\x34\x5c\x31\x32\x38\x5c\x31\x39\x36\x20"
        spaced = b"\x33\x32\x20\x36\x34\x20\x31\x32\x38\x20\x31\x39\x36\x20"
        space_ds_bytes = self.ds_bytes.replace(existing, spaced)
        fixer.fix_separator(b" ", for_VRs=["DS", "IS"], process_unknown_VRs=False)
        ds = filereader.read_dataset(
            BytesIO(space_ds_bytes), is_little_endian=True, is_implicit_VR=True
        )
        got = ds.ROIContourSequence[0].ContourSequence[1].ContourData

        expected = [32.0, 64.0, 128.0, 196.0]
        if have_numpy and config.use_DS_numpy:
            assert np.allclose(expected, got)
        else:
            assert expected == got

    @pytest.mark.filterwarnings("ignore:Unknown DICOM tag")
    def test_process_unknown_vr(self):
        bad_vr_bytes = self.ds_bytes
        # tag (0900,0010), length 4, value "1,2"
        bad_vr_bytes += b"\x00\x09\x10\x00\x04\x00\x00\x00\x31\x2c\x32\x20"
        fixer.fix_separator(b",", for_VRs=["DS", "IS"], process_unknown_VRs=True)
        ds = filereader.read_dataset(
            BytesIO(bad_vr_bytes), is_little_endian=True, is_implicit_VR=True
        )

        msg = (
            r"VR lookup failed for the raw element with tag \(0900,0010\) - setting "
            "VR to 'UN'"
        )
        with pytest.warns(UserWarning, match=msg):
            got = ds.get((0x0900, 0x0010))
            assert got.value == b"1\\2 "

        # with process_unknown_VRs=False, unknown VR separator is not replaced
        fixer.fix_separator(b",", for_VRs=["DS", "IS"], process_unknown_VRs=False)
        ds = filereader.read_dataset(
            BytesIO(bad_vr_bytes), is_little_endian=True, is_implicit_VR=True
        )

        msg = (
            r"VR lookup failed for the raw element with tag \(0900,0010\) - setting "
            "VR to 'UN'"
        )
        with pytest.warns(UserWarning, match=msg):
            got = ds.get((0x0900, 0x0010))
            assert got.value == b"1,2 "


class TestLeanRead:
    def test_explicit_little(self):
        p = get_testdata_file("CT_small.dcm")
        ds = dcmread(p)
        assert ds.file_meta.TransferSyntaxUID == ExplicitVRLittleEndian
        with dicomfile(p) as ds:
            assert ds.preamble is not None
            for elem in ds:
                if elem[0] == (0x7FE0, 0x0010):
                    assert elem[2] == 32768

    def test_implicit_little(self):
        p = get_testdata_file("MR_small_implicit.dcm")
        ds = dcmread(p)
        assert ds.file_meta.TransferSyntaxUID == ImplicitVRLittleEndian
        with dicomfile(p) as ds:
            assert ds.preamble is not None
            for elem in ds:
                if elem[0] == (0x7FE0, 0x0010):
                    assert elem[2] == 8192

    def test_explicit_big(self):
        p = get_testdata_file("MR_small_bigendian.dcm")
        ds = dcmread(p)
        assert ds.file_meta.TransferSyntaxUID == ExplicitVRBigEndian
        with dicomfile(p) as ds:
            assert ds.preamble is not None
            for elem in ds:
                if elem[0] == (0x7FE0, 0x0010):
                    assert elem[2] == 8192

    def test_no_tsyntax(self):
        p = get_testdata_file("meta_missing_tsyntax.dcm")
        ds = dcmread(p)
        assert "TransferSyntaxUID" not in ds.file_meta
        msg = "No transfer syntax in file meta info"
        with dicomfile(p) as ds:
            assert ds.preamble is not None
            with pytest.raises(NotImplementedError, match=msg):
                for elem in ds:
                    pass

    def test_no_meta(self):
        p = get_testdata_file("no_meta.dcm")
        msg = "No transfer syntax in file meta info"
        with dicomfile(p) as ds:
            assert ds.preamble is None
            with pytest.raises(NotImplementedError, match=msg):
                for elem in ds:
                    pass

    def test_UN_sequence(self):
        p = get_testdata_file("UN_sequence.dcm")
        msg = "This reader does not handle undefined length except for SQ"
        with dicomfile(p) as ds:
            with pytest.raises(NotImplementedError, match=msg):
                for elem in ds:
                    pass


@contextmanager
def save_private_dict():
    saved_private_dict = copy.deepcopy(private_dictionaries)
    try:
        yield
    finally:
        private_dictionaries.clear()
        private_dictionaries.update(saved_private_dict)
