.. _guide_character_sets:

Character Sets
==============

.. currentmodule:: pydicom

Text elements in DICOM, such as *Patient's Name* or *Institution Name*, are
stored as bytes. The (0008,0005) *Specific Character Set* element says which
character set those bytes use; when it is absent the default character
repertoire (ASCII) applies. *pydicom* uses *Specific Character Set* to decode
text values when a dataset is read, and to encode them when it is written, so
in Python you work with :class:`str` values.

The available terms are listed in :dcm:`Part 3, C.12.1.1.2
<part03/sect_C.12.html#sect_C.12.1.1.2>` of the DICOM Standard. Common ones
for non-Latin text are:

================================  =========================================
*Specific Character Set*          Used for
================================  =========================================
``ISO_IR 192``                    UTF-8, any language
``GB18030``, ``GBK``              Chinese
``ISO 2022 IR 87``                Japanese (Kanji), with code extensions
``ISO 2022 IR 149``               Korean, with code extensions
``ISO_IR 100``                    Latin alphabet No. 1 (Western European)
================================  =========================================

Reading
-------

When a dataset is read, text values are decoded with the character set in
*Specific Character Set*. The original bytes of a
:class:`~valuerep.PersonName` are kept in
:attr:`~valuerep.PersonName.original_string`::

    >>> from io import BytesIO
    >>> from pydicom import Dataset, dcmread
    >>> ds = Dataset()
    >>> ds.SpecificCharacterSet = "ISO_IR 192"
    >>> ds.PatientName = "王^小明"
    >>> ds.InstitutionName = "範例醫院"
    >>> buffer = BytesIO()
    >>> ds.save_as(buffer, implicit_vr=False, little_endian=True, enforce_file_format=False)
    >>> buffer.seek(0)
    0
    >>> ds = dcmread(buffer, force=True)
    >>> ds.PatientName.family_name, ds.PatientName.given_name
    ('王', '小明')
    >>> ds.InstitutionName
    '範例醫院'
    >>> ds["PatientName"].value.original_string
    b'\xe7\x8e\x8b^\xe5\xb0\x8f\xe6\x98\x8e'

Writing
-------

Set *Specific Character Set* to a character set that can represent all of
your text **before** the dataset is written. *pydicom* does not choose or
change it for you. If a value can't be encoded with the given character set,
*pydicom* warns and writes replacement characters, so the text is lost::

    >>> ds = Dataset()  # no Specific Character Set: ASCII
    >>> ds.PatientName = "王^小明"
    >>> ds.save_as(BytesIO(), implicit_vr=False, little_endian=True, enforce_file_format=False)  # doctest: +SKIP
    UserWarning: Failed to encode value with encodings: iso8859 - using replacement characters in encoded string

``ISO_IR 192`` (UTF-8) can encode any text and is the simplest choice for new
datasets. Use another character set only when a receiving system requires
it.

Person names in several representations
---------------------------------------

A *Person Name* value can have up to three component groups, separated by
``=``: alphabetic, ideographic and phonetic. They are often used for names
written in Chinese, Japanese or Korean characters together with a romanized
form. Use :meth:`~valuerep.PersonName.from_named_components` to build such a
value, and the :attr:`~valuerep.PersonName.alphabetic`,
:attr:`~valuerep.PersonName.ideographic` and
:attr:`~valuerep.PersonName.phonetic` properties to read each group::

    >>> from pydicom.valuerep import PersonName
    >>> name = PersonName.from_named_components(
    ...     family_name="Wang",
    ...     given_name="Xiaoming",
    ...     family_name_ideographic="王",
    ...     given_name_ideographic="小明",
    ...     encodings=["ISO_IR 192"],
    ... )
    >>> str(name)
    'Wang^Xiaoming=王^小明'
    >>> name.alphabetic, name.ideographic
    ('Wang^Xiaoming', '王^小明')

The same value written with ``GB18030`` keeps the alphabetic group in ASCII
and encodes the ideographic group as GB18030::

    >>> ds = Dataset()
    >>> ds.SpecificCharacterSet = "GB18030"
    >>> ds.PatientName = name
    >>> buffer = BytesIO()
    >>> ds.save_as(buffer, implicit_vr=False, little_endian=True, enforce_file_format=False)
    >>> buffer.seek(0)
    0
    >>> ds = dcmread(buffer, force=True)
    >>> ds.PatientName.ideographic
    '王^小明'
    >>> ds["PatientName"].value.original_string
    b'Wang^Xiaoming=\xcd\xf5^\xd0\xa1\xc3\xf7'

Character sets with code extensions (the ``ISO 2022 ...`` terms) switch
between character sets inside a value with escape sequences; *pydicom*
handles those when decoding and encoding. Functions for working with
character sets directly, such as :func:`~charset.decode_element` and
:func:`~charset.encode_string`, are in :mod:`pydicom.charset`; see
:ref:`api_charset`.

.. note::

    The names in the examples are made up.
