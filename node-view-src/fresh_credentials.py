"""Node-specific settings and atomic config helpers for fresh installations."""
import json
import os
from pathlib import Path
import secrets
from urllib.parse import quote, urlencode

SETTINGS = json.loads(Path('/etc/loho-node-manager/node.json').read_text())
CONFIG = Path('/usr/local/etc/xray/config.json')
XRAY = '/usr/local/bin/xray'
DOMAIN, PORT = SETTINGS['domain'], SETTINGS['port']
REALITY = SETTINGS['reality']
GUARD_TAG = 'loho-reality-guard'
GUARD_OUTBOUND = 'loho-reality-pass'


def validate_guard(config):
    guards = [b for b in config.get('inbounds', []) if b.get('tag') == GUARD_TAG]
    expected = {'address':'127.0.0.1','port':REALITY['local_port'],'network':'tcp'}
    expected_sniffing = {'enabled':True,'destOverride':['tls'],'routeOnly':True}
    rules = config.get('routing', {}).get('rules', [])
    expected_rules = [
        {'type':'field','inboundTag':[GUARD_TAG],'domain':['full:'+REALITY['sni']],'outboundTag':GUARD_OUTBOUND},
        {'type':'field','inboundTag':[GUARD_TAG],'outboundTag':'block'},
    ]
    passes = [b for b in config.get('outbounds', []) if b.get('tag') == GUARD_OUTBOUND]
    blocks = [b for b in config.get('outbounds', []) if b.get('tag') == 'block']
    if (len(config.get('inbounds', [])) != 2 or len(guards) != 1
            or guards[0].get('protocol') != 'dokodemo-door'
            or guards[0].get('listen') != '0.0.0.0' or guards[0].get('port') != REALITY['port']
            or guards[0].get('settings') != expected or guards[0].get('sniffing') != expected_sniffing
            or rules[:2] != expected_rules or len(passes) != 1
            or len(blocks) != 1 or blocks[0].get('protocol') != 'blackhole'
            or passes[0].get('protocol') != 'freedom'
            or passes[0].get('settings') != {'redirect':'127.0.0.1:'+str(REALITY['local_port']),'proxyProtocol':2}):
        raise ValueError('REALITY 入口的 SNI 防护配置不一致，未修改配置。')


def managed_inbound(config):
    found = [b for b in config.get('inbounds', []) if b.get('tag') == REALITY['inbound_tag']]
    if len(found) != 1 or not isinstance(found[0].get('settings', {}).get('clients'), list):
        raise ValueError('没有找到唯一的受管理节点入站，未修改配置。')
    inbound = found[0]
    stream = inbound.get('streamSettings', {})
    if inbound.get('protocol') != 'vless' or stream.get('network') != 'xhttp' or stream.get('security') != 'reality':
        raise ValueError('受管理节点入站的协议或安全方式不一致，未修改配置。')
    if (inbound.get('listen') != '127.0.0.1' or inbound.get('port') != REALITY['local_port']
            or stream.get('sockopt', {}).get('acceptProxyProtocol') is not True):
        raise ValueError('REALITY 后端必须只监听本机并保留来源地址，未修改配置。')
    identity = stream.get('realitySettings', {})
    if (identity.get('target') != REALITY['sni'] + ':443'
            or identity.get('serverNames') != [REALITY['sni']]
            or not REALITY['short_id'] or identity.get('shortIds') != [REALITY['short_id']]
            or stream.get('xhttpSettings') != {'path':REALITY['path'],'mode':'packet-up'}):
        raise ValueError('REALITY 目标、身份标识或 XHTTP 参数与节点设置不一致，未修改配置。')
    validate_guard(config)
    return inbound


def link(client, label):
    query = {'encryption':'none','security':'reality','type':'xhttp','mode':'packet-up',
             'sni':REALITY['sni'],'fp':REALITY['fingerprint'],'pbk':REALITY['public_key'],
             'sid':REALITY['short_id'],'path':REALITY['path']}
    return 'vless://%s@%s:%s?%s#%s' % (
        client['id'], DOMAIN, REALITY['port'], urlencode(query, quote_via=quote), quote(label))


def replace(path, data, metadata=None, mode=0o600):
    temporary = path.with_name(path.name + '.tmp-' + secrets.token_hex(4))
    try:
        with temporary.open('wb') as stream:
            os.fchmod(stream.fileno(), mode if metadata is None else metadata.st_mode & 0o777)
            if metadata is not None:
                os.fchown(stream.fileno(), metadata.st_uid, metadata.st_gid)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(str(temporary), str(path))
    finally:
        if temporary.exists():
            temporary.unlink()
