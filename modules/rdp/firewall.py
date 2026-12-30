"""Interactive, additive firewalld/UFW support for Lamco's default TCP listener."""
import argparse
import ipaddress
import json
import os
import re
import shutil
import subprocess
import sys

PORT = "3389"
PRIVATE = tuple(map(ipaddress.ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))
TAILNET = tuple(map(ipaddress.ip_network, ("100.64.0.0/10", "fd7a:115c:a1e0::/48")))


def run(*args):
    return subprocess.check_output(args, text=True, env={**os.environ, "LC_ALL": "C"}).strip()


def manager():
    firewalld = shutil.which("firewall-cmd") and subprocess.run(
        ["systemctl", "is-active", "--quiet", "firewalld.service"]).returncode == 0
    ufw = shutil.which("ufw") and run("sudo", "ufw", "status").startswith("Status: active")
    if firewalld and ufw:
        raise ValueError("firewalld 和 UFW 同时启用，请手动核对规则")
    return "firewalld" if firewalld else "ufw" if ufw else None


def choose():
    print("远程桌面 TCP 3389 允许谁连接？仅添加规则，已有的放行范围不会缩小。")
    print("  1  保留现有规则（默认）   2  指定 IP 或网段   3  局域网")
    print("  4  Tailscale             5  所有来源（包括可达的公网地址）")
    answer = input("选择 [1-5，默认 1] > ").strip()
    if answer == "2":
        return str(network(input("输入可信来源 IP 或 CIDR > ").strip()))
    if answer not in ("", "1", "3", "4", "5"):
        raise ValueError("无效选择，未修改防火墙")
    return {"3": "lan", "4": "tailscale", "5": "all"}.get(answer, "keep")


def network(text):
    if "%" in text:
        raise ValueError("来源地址不能包含接口标识")
    net = ipaddress.ip_network(text, strict=True)
    if (net.prefixlen == 0 or net.network_address.is_unspecified or
            net.is_multicast or net.is_loopback):
        raise ValueError("请输入有效的单个来源 IP 或 CIDR。放行所有来源请单独选择 all")
    return net


def interfaces(source):
    # Derive LAN prefixes only from private addresses on default-route interfaces.
    if source == "lan":
        devices = {route["dev"] for route in json.loads(run("ip", "-j", "-4", "route", "show", "default"))
                   if "dev" in route and not route["dev"].startswith(("tun", "wg", "tailscale", "docker", "br-", "virbr"))}
    else:
        devices = {"tailscale0"}
    result = []
    for dev in json.loads(run("ip", "-j", "address", "show", "up")):
        if dev["ifname"] not in devices:
            continue
        for entry in dev.get("addr_info", []):
            if entry.get("scope") != "global":
                continue
            addr = ipaddress.ip_interface(f'{entry["local"]}/{entry["prefixlen"]}')
            if source == "lan":
                if addr.version == 4 and addr.network.prefixlen < 32 and any(
                        addr.network.subnet_of(block) for block in PRIVATE):
                    result.append((dev["ifname"], str(addr.network), None))
            else:
                for block in TAILNET:
                    if addr.ip in block:
                        result.append((dev["ifname"], str(block), str(addr.ip)))
    if not result:
        raise ValueError("未找到匹配的网络，请连接后重试或指定来源 IP")
    return list(dict.fromkeys(result))


def zone_for(device):
    if device:
        try:
            zone = run("sudo", "firewall-cmd", f"--get-zone-of-interface={device}")
        except subprocess.CalledProcessError as exc:
            if exc.output.strip() != "no zone":
                raise
            return zone_for(None)
        if zone == "no zone":
            return zone_for(None)
    else:
        zone = run("sudo", "firewall-cmd", "--get-default-zone")
    if not re.fullmatch(r"[a-zA-Z0-9_.-]+", zone):
        raise ValueError("未识别防火墙区域")
    return zone


def firewalld_option(source, destination):
    if source == "all":
        return f"port={PORT}/tcp"
    net = network(source)
    target = f' destination address="{destination}"' if destination else ""
    return (f'rich-rule=rule family="ipv{net.version}" source address="{net}"{target} '
            f'port port="{PORT}" protocol="tcp" accept')


def apply_firewalld(zone, option):
    # Do not reload the firewall or copy unrelated runtime changes to disk.
    for scope in ([], ["--permanent"]):
        cmd = ["sudo", "firewall-cmd", f"--zone={zone}", *scope]
        try:
            run(*cmd, f"--query-{option}")
        except subprocess.CalledProcessError as exc:
            if exc.returncode != 1 or exc.output.strip() != "no":
                raise
            run(*cmd, f"--add-{option}")
            run(*cmd, f"--query-{option}")


def ufw_rule(source):
    if source == "all":
        return ["allow", f"{PORT}/tcp"]
    if source == "tailscale":
        return ["allow", "in", "on", "tailscale0", "to", "any", "port", PORT, "proto", "tcp"]
    net = network(source)
    addr = str(net.network_address) if net.prefixlen == net.max_prefixlen else str(net)
    return ["allow", "in", "proto", "tcp", "from", addr, "to", "any", "port", PORT]


def apply(backend, source, zone=None):
    if source == "keep":
        return
    if zone is not None and (backend != "firewalld" or not re.fullmatch(r"[a-zA-Z0-9_.-]+", zone)):
        raise ValueError("--zone 仅适用于有效的 firewalld 区域")
    if source == "all":
        scopes = [(None, "all", None)]
    elif source in ("lan", "tailscale"):
        scopes = interfaces(source)
    else:
        scopes = [(None, str(network(source)), None)]
    if backend == "firewalld":
        rules = [(zone or zone_for(dev), firewalld_option(src, target)) for dev, src, target in scopes]
        for name, option in dict.fromkeys(rules):
            print(f"firewalld 区域 {name}，{option}", flush=True)
            apply_firewalld(name, option)
    elif backend == "ufw":
        sources = ["tailscale"] if source == "tailscale" else list(dict.fromkeys(src for _, src, _ in scopes))
        existing = {line.partition(" comment ")[0] for line in run("sudo", "ufw", "show", "added").splitlines()}
        for src in sources:
            rule = ufw_rule(src)
            print("UFW", *rule, flush=True)
            if " ".join(["ufw", *rule]) not in existing:
                print(run("sudo", "ufw", *rule))
    else:
        raise ValueError("没有支持的防火墙")
    print("已处理 TCP 3389 规则，未改变服务启停或自启状态。")


def main():
    parser = argparse.ArgumentParser(description="配置 Lamco 默认 TCP 3389 入站访问")
    parser.add_argument("--source", help="keep、单个 IP、CIDR、lan、tailscale 或 all")
    parser.add_argument("--zone", help="指定 firewalld 区域，默认按接口或默认区域选择")
    args = parser.parse_args()
    os.umask(0o022)
    if os.geteuid() == 0:
        parser.error("请使用普通用户，修改防火墙时脚本会调用 sudo")
    if args.source == "keep":
        return
    if args.source is None and not sys.stdin.isatty():
        print("非交互安装，保留防火墙规则。需要放行时运行 ./install.sh --rdp-firewall")
        return
    if not shutil.which("lamco-rdp-server"):
        print("未安装 Lamco，跳过防火墙配置。")
        return
    backend = manager()
    if not backend:
        print("未检测到启用的 firewalld 或 UFW，未修改规则。其他防火墙需单独检查 TCP 3389。")
        return
    print(f"检测到 {backend}。如使用自定义 RDP 端口，请保留原规则并另行配置。")
    if args.source is None:
        print("现有 TCP 3389 相关规则（不含其他覆盖规则）：")
        if backend == "firewalld":
            zone = args.zone if args.zone is not None else zone_for(None)
            if not re.fullmatch(r"[a-zA-Z0-9_.-]+", zone):
                raise ValueError("无效的防火墙区域")
            print("查询区域", zone)
            rules = run("sudo", "firewall-cmd", f"--zone={zone}", "--list-all")
        else:
            rules = run("sudo", "ufw", "status")
        print("\n".join(line.strip() for line in rules.splitlines()
                        if PORT in line or "rdp" in line.split()) or "未发现显式规则")
        while True:
            try:
                apply(backend, choose(), args.zone)
                return
            except ValueError as error:
                print(f"{error}。请重新选择，或按回车保留现状。", file=sys.stderr)
    apply(backend, args.source, args.zone)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError, EOFError) as error:
        sys.exit(f"远程桌面防火墙配置未完成，请核对规则后运行 ./install.sh --rdp-firewall 重试。{error}")
