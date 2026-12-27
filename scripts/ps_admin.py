"""ps-admin 管理入口。沿用 ps-cli 的认证、快照、命令处理和回读流程。"""
import argparse
import sys

import object_operations as operations
import peoplesoft_api as ps


COMMANDS = ('message-catalog', 'service', 'service-op')


def main(argv=None):
    parser = argparse.ArgumentParser(prog='ps-admin', description=__doc__, allow_abbrev=False)
    parser.add_argument('--environment', required=True, help='仅本次命令使用的读写分离环境')
    sub = parser.add_subparsers(dest='cmd', required=True)
    operations.add_parsers(sub, commands=COMMANDS)
    for child in sub.choices.values():
        child.allow_abbrev = False
        child.add_argument('--timeout', type=int, metavar='SECONDS', help='单次请求超时秒数')
    args = parser.parse_args(argv)
    if not args.environment.strip():
        parser.error('必须明确指定 --environment。')
    if args.op not in operations.READS and args.op != 'list' and not (args.project or '').strip():
        parser.error('写入和写入预演需要明确指定 --project。')
    if args.timeout is not None and args.timeout <= 0:
        parser.error('--timeout 必须为正整数。')
    try:
        ps._reload_runtime(args.environment)
    except (OSError, KeyError, TypeError, ValueError):
        parser.error('请检查指定环境及本机配置。')
    if ps.ENVIRONMENT != args.environment or ps._cfg.get('metadata_api_layout') != 'split':
        parser.error('指定环境未匹配或未启用 split 读写分离。')
    ps.REQUEST_TIMEOUT = args.timeout
    try:
        ps._dispatch(args)
    except (ps.PSAuthError, ps.PSAPIError) as exc:
        print(f'ERROR: {exc.detail[:2000]}', file=sys.stderr)
        if exc.hint:
            print(exc.hint, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
