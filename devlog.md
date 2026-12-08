# CS 4348 Project 3 Development Log

## Session 1 — Index file header

### Plan

I’ll start by implementing the create command. It should create a
512-byte file containing the magic bytes 4348PRJ3, a root block ID
of zero, and a next block ID of one. I’ll test the file size and
header contents and check that creating an existing file fails
without modifying it.