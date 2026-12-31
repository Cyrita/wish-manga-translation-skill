"""One-time install / local refresh from an already downloaded copy."""
import sys

sys.dont_write_bytecode = True


def main():
    if sys.version_info < (3, 9):
        print("请先安装 Python 3.9 或更高版本。")
        return 1
    from studio import doctor, install
    if doctor.main([]):
        print("环境检查未通过，未更改已安装的 Skill。")
        return 1
    return install.main([])


if __name__ == "__main__":
    sys.exit(main())
