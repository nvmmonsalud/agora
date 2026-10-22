"""Fail CI when tests were skipped or the requested suite collected no cases."""
import sys
import xml.etree.ElementTree as ET


def main() -> int:
    cases = ET.parse(sys.argv[1]).findall(".//testcase")
    skipped = [case.attrib["name"] for case in cases if case.find("skipped") is not None]
    if not cases or skipped:
        print("Test suite empty or skipped checks: " + ", ".join(skipped))
        return 1
    print(f"{len(cases)} test cases executed without skips.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
