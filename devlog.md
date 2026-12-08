# CS 4348 Project 3 Development Log

## Session 1 — Index file header

### Plan

I’ll start by implementing the create command. It should create a
512-byte file containing the magic bytes 4348PRJ3, a root block ID
of zero, and a next block ID of one. I’ll test the file size and
header contents and check that creating an existing file fails
without modifying it.

### Reflection

I implemented the create command and a header-reading function. The
header stores the magic bytes, root block ID, and next block ID in
a 512-byte block. I used big-endian unsigned 8-byte integers for
the IDs and exclusive file creation to protect existing files.

I ran a temporary-file test that checked the header contents and
file size. Creating the same file again returned an error and
preserved its contents. The header reader also rejected an
incomplete file. All checks passed.