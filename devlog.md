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

## Session 2 — B-tree node storage

### Plan

I’ll implement reading and writing individual B-tree nodes using the
required binary layout. I’ll test that a node occupies one 512-byte
block and that its IDs, keys, values, and child pointers are preserved.

### Reflection

I implemented the Node class and functions to read and write node
blocks. Each node stores its block ID, parent ID, key count,
19 key slots, 19 value slots, and 20 child pointers. I padded the
488-byte node data to fill one 512-byte block.

The test preserved the keys and values after writing and reading,
including zero and the maximum unsigned 64-bit integer. A full
19-key node also passed. The file contained a header and one node,
giving a total size of 1,024 bytes.

## Session 3 — Initial insertion and search

### Plan

I’ll add insert and search commands using the node storage functions.
I’ll create the root on the first insertion, keep keys and values
sorted together, and test persistence across separate command runs.
I’ll handle a full leaf before implementing node splits.

### Reflection

I added insert and search commands. The first insertion creates the
root node, and later insertions keep keys and their values sorted
together. Search finds the correct position within a node and can
follow child pointers.

I tested 19 pairs using separate program runs and retrieved every
value successfully. Duplicate keys, negative integers, oversized
integers, missing keys, and insertion into a full leaf returned
errors without changing the file. Node splitting is the next step.