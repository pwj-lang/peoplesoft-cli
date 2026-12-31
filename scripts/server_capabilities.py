"""Read the deployed metadata handlers' declarations. Never cache across calls."""
import json
import re


ENDPOINT = "AI_LIST_DEFN.v1/"
VERSION = 1
FEATURES = {
    "record": {"alterValues": bool, "alterRecoveryVersion": int, "alterTempInstancesVersion": int, "optTrigDefault": bool,
               "optionalFieldProperty": bool, "optionalFields": bool},
    "page": {"controlPropertyVersion": int},
    "portal": {"crefGroupletDefaults": bool, "crefVisibility": bool},
}


def fetch(api):
    """None is reserved for an older list handler explicitly rejecting the new kind."""
    try:
        data = api._api_call(ENDPOINT, {"kind": "capabilities"})
    except api.PSAPIError as exc:
        if exc.code == 400 and re.match(
                r"^(?:API Error \[400\]:\s*)?Unsupported list kind(?:\s*\(0,0\)|\s*$)", exc.detail):
            return None
        raise
    if not isinstance(data, dict) or data.get("kind") != "capabilities":
        raise api.PSAPIError("能力查询响应无效，无法确认服务端能力。")
    version = data.get("capabilityVersion")
    if type(version) is not int or version != VERSION:
        raise api.PSAPIError("无法识别服务端能力协议版本，请核对 CLI 和服务端。")
    groups, missing = data.get("capabilities"), data.get("unavailable")
    if (not isinstance(groups, dict) or not isinstance(missing, list)
            or not all(isinstance(v, str) for v in missing)
            or len(set(missing)) != len(missing) or set(groups).intersection(missing)):
        raise api.PSAPIError("服务端能力分组无效或相互矛盾。")
    for group, fields in FEATURES.items():
        values = groups.get(group, {})
        if not isinstance(values, dict):
            raise api.PSAPIError(f"服务端能力分组 {group} 格式无效。")
        for name, expected in fields.items():
            if name in values and (type(values[name]) is not expected
                                   or (expected is int and values[name] < 0)):
                raise api.PSAPIError(f"服务端能力 {group}.{name} 的值无效。")
    return data


def value(report, group, key):
    return report["capabilities"].get(group, {}).get(key)


def require(api, report, group, key):
    flag = value(report, group, key)
    if flag is not True:
        status = "明确不支持" if flag is False else "未确认支持"
        raise api.PSAPIError(f"服务端{status} {group}.{key}，尚未写入。请核对处理类绑定和补丁。")


def page_control_version(api, snapshot, current):
    # A deployment can change read/write support without changing the Page version.
    versions = [data.get("controlPropertyVersion") for data in (snapshot, current)]
    if any(type(v) is not int or v < 1 for v in versions):
        return 0
    read_version = min(versions)
    report = fetch(api)
    if report is None:
        return read_version
    write_version = value(report, "page", "controlPropertyVersion")
    if write_version is None:
        raise api.PSAPIError("无法确认 Page 写入处理类的控件属性版本，尚未写入。")
    return min(read_version, write_version)


def describe(report):
    if report is None:
        return "旧版列表接口未提供能力声明，沿用原有兼容检查。"
    def display(v):
        if v is None:
            return "未知"
        if type(v) is bool:
            return "支持" if v else "不支持"
        return str(v)
    return "\n".join(f"{group}  " + "  ".join(
        f"{key}={display(value(report, group, key))}" for key in keys)
        for group, keys in FEATURES.items())


def command(api, args):
    report = fetch(api)
    if args.json:
        result = report if report is not None else {
            "kind": "capabilities", "capabilityVersion": None,
            "capabilities": {}, "unavailable": list(FEATURES),
        }
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"环境 {api.ENVIRONMENT}  ·  服务端能力（不代表当前账号写权限）")
        print(describe(report))
