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

Which elements it applies to
----------------------------

*Specific Character Set* only applies to elements with one of these value
representations (see :dcm:`Part 5, Sections 6.1.2.3 and 6.1.2.4
<part05/chapter_6.html#sect_6.1.2.3>` and :dcm:`Table 6.2-1
<part05/sect_6.2.html#table_6.2-1>`):

* **SH** (Short String), **LO** (Long String) and **UC** (Unlimited
  Characters)
* **ST** (Short Text), **LT** (Long Text) and **UT** (Unlimited Text)
* **PN** (Person Name)

All other string VRs always use the default character repertoire, whatever
the value of *Specific Character Set*. This includes **CS** (Code String,
for example *Patient's Sex* or *Modality*), **AE**, **AS**, **DS**, **IS**,
**UI** and **UR**, and the date and time VRs **DA**, **DT** and **TM**.
*pydicom* only uses *Specific Character Set* when decoding and encoding values
of the VRs listed above.

Some further rules from the Standard:

* Private Creator values use the default character repertoire, even though
  their VR is LO (:dcm:`Part 5, Section 7.8.1
  <part05/sect_7.8.html#sect_7.8.1>`).
* A sequence item uses the *Specific Character Set* of the dataset that
  contains it, unless the item has its own *Specific Character Set*
  (:dcm:`Part 5, Section 7.5.3 <part05/sect_7.5.3.html>`).

Reading
-------

When a dataset is read, text values are decoded with the character set in
*Specific Character Set*. The original bytes of a
:class:`~valuerep.PersonName` are kept in
:attr:`~valuerep.PersonName.original_string`. This example uses the name from
:dcm:`Part 5, Annex J.1 <part05/chapter_J.html#sect_J.1>`, encoded as UTF-8::

    >>> from io import BytesIO
    >>> from pydicom import Dataset, dcmread
    >>> ds = Dataset()
    >>> ds.SpecificCharacterSet = "ISO_IR 192"
    >>> ds.PatientName = "Wang^XiaoDong=王^小東="
    >>> buffer = BytesIO()
    >>> ds.save_as(buffer, implicit_vr=False, little_endian=True, enforce_file_format=False)
    >>> buffer.seek(0)
    0
    >>> ds = dcmread(buffer, force=True)
    >>> ds.PatientName.ideographic
    '王^小東'
    >>> ds["PatientName"].value.original_string
    b'Wang^XiaoDong=\xe7\x8e\x8b^\xe5\xb0\x8f\xe6\x9d\xb1'

The bytes are the same as in Annex J.1, except that *pydicom* drops the empty
trailing component group, and with it the final ``=``.

Writing
-------

Set *Specific Character Set* to a character set that can represent all of
your text **before** the dataset is written. *pydicom* does not choose or
change it for you. If a value can't be encoded with the given character set,
*pydicom* warns and writes replacement characters, so the text is lost::

    >>> ds = Dataset()  # no Specific Character Set: ASCII
    >>> ds.PatientName = "Wang^XiaoDong=王^小東="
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
:attr:`~valuerep.PersonName.phonetic` properties to read each group. This
example uses the name from :dcm:`Part 5, Annex J.3
<part05/sect_J.3.html>`::

    >>> from pydicom.valuerep import PersonName
    >>> name = PersonName.from_named_components(
    ...     family_name="Wang",
    ...     given_name="XiaoDong",
    ...     family_name_ideographic="王",
    ...     given_name_ideographic="小东",
    ...     encodings=["GB18030"],
    ... )
    >>> str(name)
    'Wang^XiaoDong=王^小东'
    >>> name.alphabetic, name.ideographic
    ('Wang^XiaoDong', '王^小东')

Written with ``GB18030``, the alphabetic group stays in ASCII and the
ideographic group is encoded as GB18030; again the bytes are the same as in
Annex J.3 without the final ``=``::

    >>> ds = Dataset()
    >>> ds.SpecificCharacterSet = "GB18030"
    >>> ds.PatientName = name
    >>> buffer = BytesIO()
    >>> ds.save_as(buffer, implicit_vr=False, little_endian=True, enforce_file_format=False)
    >>> buffer.seek(0)
    0
    >>> ds = dcmread(buffer, force=True)
    >>> ds.PatientName.ideographic
    '王^小东'
    >>> ds["PatientName"].value.original_string
    b'Wang^XiaoDong=\xcd\xf5^\xd0\xa1\xb6\xab'

Character sets with code extensions (the ``ISO 2022 ...`` terms) switch
between character sets inside a value with escape sequences; *pydicom*
handles those when decoding and encoding. This example uses the Japanese name
from :dcm:`Part 5, Annex H.3.1 <part05/sect_H.3.html#sect_H.3.1>`, where the
first value of *Specific Character Set* is empty (the default repertoire)::

    >>> ds = Dataset()
    >>> ds.SpecificCharacterSet = ["", "ISO 2022 IR 87"]
    >>> ds.PatientName = "Yamada^Tarou=山田^太郎=やまだ^たろう"
    >>> buffer = BytesIO()
    >>> ds.save_as(buffer, implicit_vr=False, little_endian=True, enforce_file_format=False)
    >>> buffer.seek(0)
    0
    >>> ds = dcmread(buffer, force=True)
    >>> ds.PatientName.phonetic
    'やまだ^たろう'
    >>> ds["PatientName"].value.original_string
    b'Yamada^Tarou=\x1b$B;3ED\x1b(B^\x1b$BB@O:\x1b(B=\x1b$B$d$^$@\x1b(B^\x1b$B$?$m$&\x1b(B'

Functions for working with character sets directly, such as
:func:`~charset.decode_element` and :func:`~charset.encode_string`, are in
:mod:`pydicom.charset`; see :ref:`api_charset`.

.. note::

    The names in the examples are the example names from DICOM
    :dcm:`Part 5, Annexes H and J <part05/chapter_H.html>`, so the encoded
    bytes can be checked against the Standard.
