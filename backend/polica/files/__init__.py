"""Reading ebook and audiobook files: what is inside, and safe names on disk.

Nothing here touches the database. Every file is untrusted: parsers have size and
count limits, archives are never unpacked to disk, and PDFs are read in a separate
process with a time and memory limit.
"""
