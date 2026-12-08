import argparse
import csv
import os
import struct
import sys
from bisect import bisect_left


BLOCK_SIZE = 512
MAGIC = b"4348PRJ3"
HEADER = struct.Struct(">8sQQ")

MIN_DEGREE = 10
MAX_KEYS = 2 * MIN_DEGREE - 1
MAX_CHILDREN = 2 * MIN_DEGREE
NODE = struct.Struct(">61Q")


class Node:
    def __init__(self, block_id, parent_id=0):
        self.block_id = block_id
        self.parent_id = parent_id
        self.keys = []
        self.values = []
        self.children = [0] * MAX_CHILDREN

    @property
    def is_leaf(self):
        return all(child_id == 0 for child_id in self.children)


def create_index(filename):
    header = HEADER.pack(MAGIC, 0, 1)
    block = header.ljust(BLOCK_SIZE, b"\0")

    # Exclusive creation protects an existing file.
    with open(filename, "xb") as index_file:
        index_file.write(block)

    print(f"Created index file: {filename}")


def read_header(index_file):
    index_file.seek(0)
    block = index_file.read(BLOCK_SIZE)

    if len(block) != BLOCK_SIZE:
        raise ValueError("Invalid index file: incomplete header.")

    magic, root_id, next_block_id = HEADER.unpack_from(block)
    if magic != MAGIC:
        raise ValueError("Invalid index file: incorrect magic bytes.")

    file_size = os.fstat(index_file.fileno()).st_size
    if file_size % BLOCK_SIZE != 0:
        raise ValueError("Invalid index file: incomplete block.")

    if next_block_id != file_size // BLOCK_SIZE:
        raise ValueError("Invalid index file: incorrect next block ID.")

    if root_id >= next_block_id:
        raise ValueError("Invalid index file: root block is outside the file.")

    if root_id == 0 and next_block_id != 1:
        raise ValueError("Invalid index file: empty tree has node blocks.")

    return root_id, next_block_id


def write_header(index_file, root_id, next_block_id):
    block = HEADER.pack(MAGIC, root_id, next_block_id)
    index_file.seek(0)
    index_file.write(block.ljust(BLOCK_SIZE, b"\0"))
    index_file.flush()


def write_node(index_file, node):
    if node.block_id < 1:
        raise ValueError("A node must have a positive block ID.")

    if len(node.keys) != len(node.values):
        raise ValueError("Each key must have a corresponding value.")

    if len(node.keys) > MAX_KEYS:
        raise ValueError("A node cannot contain more than 19 keys.")

    if len(node.children) != MAX_CHILDREN:
        raise ValueError("A node must have exactly 20 child pointers.")

    padded_keys = node.keys + [0] * (MAX_KEYS - len(node.keys))
    padded_values = node.values + [0] * (MAX_KEYS - len(node.values))

    block = NODE.pack(
        node.block_id,
        node.parent_id,
        len(node.keys),
        *padded_keys,
        *padded_values,
        *node.children,
    )

    index_file.seek(node.block_id * BLOCK_SIZE)
    index_file.write(block.ljust(BLOCK_SIZE, b"\0"))
    index_file.flush()


def read_node(index_file, block_id):
    file_size = os.fstat(index_file.fileno()).st_size
    if block_id < 1 or block_id * BLOCK_SIZE >= file_size:
        raise ValueError("Invalid node block ID.")

    index_file.seek(block_id * BLOCK_SIZE)
    block = index_file.read(BLOCK_SIZE)
    if len(block) != BLOCK_SIZE:
        raise ValueError("Invalid index file: incomplete node.")

    fields = NODE.unpack_from(block)
    stored_id, parent_id, key_count = fields[:3]

    if stored_id != block_id:
        raise ValueError("Invalid index file: node block ID mismatch.")

    if key_count > MAX_KEYS:
        raise ValueError("Invalid index file: too many keys in node.")

    node = Node(stored_id, parent_id)
    node.keys = list(fields[3:3 + key_count])
    node.values = list(fields[22:22 + key_count])
    node.children = list(fields[41:61])
    return node


def unsigned_integer(text):
    if not text.isascii() or not text.isdecimal():
        raise argparse.ArgumentTypeError(
            "Expected an unsigned decimal integer."
        )

    try:
        number = int(text)
    except ValueError as error:
        raise argparse.ArgumentTypeError(
            "Integer must be between 0 and 18446744073709551615."
        ) from error

    if number > 2**64 - 1:
        raise argparse.ArgumentTypeError(
            "Integer must be between 0 and 18446744073709551615."
        )

    return number


def search_tree(index_file, root_id, key):
    block_id = root_id

    while block_id != 0:
        node = read_node(index_file, block_id)
        position = bisect_left(node.keys, key)

        if position < len(node.keys) and node.keys[position] == key:
            return node.values[position]

        block_id = node.children[position]
        del node

    return None


def split_child(index_file, parent_id, position, next_block_id):
    parent = read_node(index_file, parent_id)
    left = read_node(index_file, parent.children[position])

    if len(parent.keys) >= MAX_KEYS or len(left.keys) != MAX_KEYS:
        raise ValueError("Invalid node sizes for splitting.")

    right = Node(next_block_id, parent_id)
    middle = MIN_DEGREE - 1

    promoted_key = left.keys[middle]
    promoted_value = left.values[middle]

    right.keys = left.keys[middle + 1:]
    right.values = left.values[middle + 1:]
    left.keys = left.keys[:middle]
    left.values = left.values[:middle]

    moved_children = []
    if not left.is_leaf:
        moved_children = left.children[MIN_DEGREE:]
        right.children = moved_children + [0] * MIN_DEGREE
        left.children = left.children[:MIN_DEGREE] + [0] * MIN_DEGREE

    left.parent_id = parent_id
    parent.keys.insert(position, promoted_key)
    parent.values.insert(position, promoted_value)

    parent.children.insert(position + 1, right.block_id)
    parent.children.pop()

    write_node(index_file, left)
    write_node(index_file, right)
    write_node(index_file, parent)

    right_id = right.block_id

    # Release these nodes before reading any moved child.
    del parent, left, right

    for child_id in moved_children:
        if child_id != 0:
            child = read_node(index_file, child_id)
            child.parent_id = right_id
            write_node(index_file, child)
            del child

    return next_block_id + 1


def insert_index(filename, key, value):
    with open(filename, "r+b") as index_file:
        root_id, next_block_id = read_header(index_file)

        if search_tree(index_file, root_id, key) is not None:
            raise ValueError(f"Key {key} already exists.")

        if root_id == 0:
            node = Node(next_block_id)
            node.keys = [key]
            node.values = [value]

            write_node(index_file, node)
            write_header(index_file, node.block_id, next_block_id + 1)
            print(f"Inserted {key},{value}")
            return

        node = read_node(index_file, root_id)
        root_is_full = len(node.keys) == MAX_KEYS
        del node

        if root_is_full:
            new_root = Node(next_block_id)
            new_root.children[0] = root_id
            write_node(index_file, new_root)

            root_id = new_root.block_id
            next_block_id += 1
            del new_root

            next_block_id = split_child(
                index_file, root_id, 0, next_block_id
            )
            write_header(index_file, root_id, next_block_id)

        block_id = root_id

        while True:
            node = read_node(index_file, block_id)
            position = bisect_left(node.keys, key)

            if node.is_leaf:
                node.keys.insert(position, key)
                node.values.insert(position, value)
                write_node(index_file, node)
                break

            child_id = node.children[position]
            del node

            child = read_node(index_file, child_id)
            child_is_full = len(child.keys) == MAX_KEYS
            del child

            if child_is_full:
                next_block_id = split_child(
                    index_file, block_id, position, next_block_id
                )
                write_header(index_file, root_id, next_block_id)

                node = read_node(index_file, block_id)
                if key > node.keys[position]:
                    position += 1
                child_id = node.children[position]
                del node

            block_id = child_id

    print(f"Inserted {key},{value}")


def search_index(filename, key):
    with open(filename, "rb") as index_file:
        root_id, _ = read_header(index_file)
        value = search_tree(index_file, root_id, key)

    if value is None:
        raise ValueError(f"Key {key} was not found.")

    print(f"{key},{value}")


def iter_pairs(index_file, root_id):
    # Store traversal positions without retaining node objects.
    stack = []
    block_id = root_id

    while block_id != 0 or stack:
        while block_id != 0:
            node = read_node(index_file, block_id)
            stack.append((block_id, 0))
            block_id = node.children[0]
            del node

        block_id, position = stack.pop()
        node = read_node(index_file, block_id)

        if position < len(node.keys):
            key = node.keys[position]
            value = node.values[position]
            next_child = node.children[position + 1]
            stack.append((block_id, position + 1))
            del node

            yield key, value
            block_id = next_child
        else:
            del node
            block_id = 0


def print_index(filename):
    with open(filename, "rb") as index_file:
        root_id, _ = read_header(index_file)
        for key, value in iter_pairs(index_file, root_id):
            print(f"{key},{value}")


def extract_index(filename, output_filename):
    with open(filename, "rb") as index_file:
        root_id, _ = read_header(index_file)

        # Exclusive creation protects an existing output file.
        with open(output_filename, "x", newline="") as output_file:
            writer = csv.writer(output_file)
            for key, value in iter_pairs(index_file, root_id):
                writer.writerow((key, value))

    print(f"Extracted index to: {output_filename}")


def load_index(filename, input_filename):
    with open(filename, "rb") as index_file:
        read_header(index_file)

    count = 0
    with open(input_filename, "r", newline="") as input_file:
        reader = csv.reader(input_file, strict=True)

        for row in reader:
            if len(row) != 2:
                raise ValueError(
                    f"CSV line {reader.line_num}: expected two fields."
                )

            try:
                key = unsigned_integer(row[0].strip())
                value = unsigned_integer(row[1].strip())
            except argparse.ArgumentTypeError as error:
                raise ValueError(
                    f"CSV line {reader.line_num}: {error}"
                ) from error

            try:
                insert_index(filename, key, value)
            except ValueError as error:
                raise ValueError(
                    f"CSV line {reader.line_num}: {error}"
                ) from error

            count += 1

    print(f"Loaded {count} pairs.")


def main():
    parser = argparse.ArgumentParser(
        description="Create and manage a disk-based B-tree index."
    )
    commands = parser.add_subparsers(dest="command", required=True)

    create_parser = commands.add_parser("create")
    create_parser.add_argument("filename")

    insert_parser = commands.add_parser("insert")
    insert_parser.add_argument("filename")
    insert_parser.add_argument("key", type=unsigned_integer)
    insert_parser.add_argument("value", type=unsigned_integer)

    search_parser = commands.add_parser("search")
    search_parser.add_argument("filename")
    search_parser.add_argument("key", type=unsigned_integer)

    load_parser = commands.add_parser("load")
    load_parser.add_argument("filename")
    load_parser.add_argument("input_filename")

    print_parser = commands.add_parser("print")
    print_parser.add_argument("filename")

    extract_parser = commands.add_parser("extract")
    extract_parser.add_argument("filename")
    extract_parser.add_argument("output_filename")

    args = parser.parse_args()

    try:
        if args.command == "create":
            create_index(args.filename)
        elif args.command == "insert":
            insert_index(args.filename, args.key, args.value)
        elif args.command == "search":
            search_index(args.filename, args.key)
        elif args.command == "load":
            load_index(args.filename, args.input_filename)
        elif args.command == "print":
            print_index(args.filename)
        elif args.command == "extract":
            extract_index(args.filename, args.output_filename)
    except (OSError, ValueError, struct.error, csv.Error) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())