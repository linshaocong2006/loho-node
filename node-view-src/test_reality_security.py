"""Validate the extracted fresh installer without modifying a running server."""
import copy
import importlib.util
import json
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

ROOT = Path(sys.argv.pop(1))
spec = importlib.util.spec_from_file_location('installer', ROOT/'installer.py')
core = importlib.util.module_from_spec(spec)
spec.loader.exec_module(core)
SETTINGS = {'domain':'node.example.net','port':5000,'api_endpoint':'127.0.0.1:10085',
            'reality':{'port':3000,'local_port':33149,'target':'www.apple.com:443',
                       'sni':'www.apple.com','path':'/random-path/','short_id':'0123456789abcdef',
                       'public_key':'fixture-public-key','fingerprint':'chrome',
                       'inbound_tag':'loho-node-reality'}}
CLIENT = {'id':'92456827-6480-4ba4-b7ba-d20d10e31813','email':'ADMIN','level':0}


def credentials():
    namespace = {'__name__':'test_credentials'}
    with patch.object(Path, 'read_text', return_value=json.dumps(SETTINGS)):
        exec(compile((ROOT/'manage_users.py').read_bytes(), 'manage_users.py', 'exec'), namespace)
    return namespace


class SecurityTests(unittest.TestCase):
    def test_single_public_entry_and_private_backend(self):
        config = core.xray_config(SETTINGS, [CLIENT], 'fixture-private-key')
        public = [b for b in config['inbounds'] if b['listen'] != '127.0.0.1']
        self.assertEqual([(b['protocol'],b['port']) for b in public], [('dokodemo-door',3000)])
        self.assertEqual([b['protocol'] for b in config['inbounds']].count('vless'), 1)
        c = credentials()
        backend = c['managed_inbound'](config)
        self.assertEqual((backend['listen'],backend['port']), ('127.0.0.1',33149))
        self.assertNotIn('proxy_pass', core.nginx_config(SETTINGS))
        self.assertNotIn('ssl_reject_handshake', core.nginx_config(SETTINGS))
        self.assertNotIn('settings', config['outbounds'][0])
        unit = core.xray_unit(SETTINGS)
        self.assertIn('Environment=GODEBUG=multipathtcp=0', unit)
        self.assertIn('User=xray\n', unit)

    def test_guard_changes_are_rejected_by_manager(self):
        source = core.xray_config(SETTINGS, [CLIENT], 'fixture-private-key')
        alterations = [
            lambda c: c['inbounds'][1].update(listen='0.0.0.0'),
            lambda c: c['inbounds'][0]['settings'].update(port=80),
            lambda c: c['inbounds'][0]['sniffing'].update(routeOnly=False),
            lambda c: c['routing']['rules'][0].update(domain=['domain:apple.com']),
            lambda c: c['routing']['rules'].reverse(),
            lambda c: c['outbounds'][2]['settings'].update(proxyProtocol=0),
            lambda c: c['outbounds'][1].update(protocol='freedom'),
            lambda c: c['inbounds'][1]['streamSettings']['realitySettings'].update(target='other.example:443'),
            lambda c: c['inbounds'][1]['streamSettings']['realitySettings'].update(shortIds=['']),
            lambda c: c['inbounds'].append({'tag':'old-tls','listen':'0.0.0.0','protocol':'vless'}),
        ]
        c = credentials()
        for change in alterations:
            config = copy.deepcopy(source)
            change(config)
            with self.subTest(change=change), self.assertRaises(ValueError):
                c['managed_inbound'](config)

    def test_link_uses_external_port_and_exports_no_private_key(self):
        uri = credentials()['link'](CLIENT, 'ADMIN')
        value = urlsplit(uri)
        self.assertEqual((value.hostname,value.port), ('node.example.net',3000))
        query = parse_qs(value.query)
        self.assertEqual(query['security'], ['reality'])
        self.assertEqual(query['type'], ['xhttp'])
        self.assertEqual(query['sni'], ['www.apple.com'])
        self.assertNotIn('privateKey', uri)
        self.assertNotIn('33149', uri)

    def test_cloudflare_and_non_public_targets_fail_before_tls(self):
        for ip in ('104.16.1.1','2606:4700::1','::ffff:104.16.1.1','127.0.0.1','169.254.169.254','224.0.0.1'):
            family = socket.AF_INET6 if ':' in ip else socket.AF_INET
            addresses = [(family,socket.SOCK_STREAM,6,'',(ip,443))]
            with self.subTest(ip=ip), patch.object(core.socket,'getaddrinfo',return_value=addresses), \
                 patch.object(core.ssl,'create_default_context') as tls:
                with self.assertRaises(ValueError):
                    core.check_reality_target('target.example.net')
                tls.assert_not_called()

    def test_bad_download_is_never_installed(self):
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            def download(*args, **kwargs):
                (work/core.ASSETS['x86_64'][0]).write_bytes(b'corrupt')
            with patch.object(core.platform,'machine',return_value='x86_64'), \
                 patch.object(core,'run',side_effect=download), patch.object(core,'write') as write, \
                 patch.object(core,'directory') as directory:
                with self.assertRaisesRegex(ValueError,'SHA256'):
                    core.download_xray(work)
                write.assert_not_called()
                directory.assert_not_called()

    def test_only_user_connections_are_collected(self):
        sys.path.insert(0, str(ROOT))
        try:
            spec = importlib.util.spec_from_file_location('test_collector', ROOT/'collector.py')
            collector = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(collector)
            guard = '2026/12/16 12:00:00.123456 from 1.2.3.4:1234 accepted tcp:127.0.0.1:33149 [loho-reality-guard -> loho-reality-pass]'
            user = '2026/12/16 12:00:00.123456 from 1.2.3.4:1234 accepted tcp:example.com:443 [loho-node-reality >> direct] email: ADMIN'
            self.assertIsNone(collector.parse_line(guard))
            self.assertEqual(collector.parse_line(user)['source'], '1.2.3.4')
        finally:
            sys.path.remove(str(ROOT))


if __name__ == '__main__':
    unittest.main()
