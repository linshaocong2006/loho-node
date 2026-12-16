"""Offline integration: real Xray client/server, SNI rejection and source IP.

Usage: python3 test_reality_transport.py EXTRACTED_SOURCE XRAY_BINARY
Only temporary loopback services and test credentials are used.
"""
import http.server
import importlib.util
import json
import os
from pathlib import Path
import re
import socket
import socketserver
import ssl
import subprocess
import sys
import tempfile
import threading
import time

SOURCE, XRAY = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
spec = importlib.util.spec_from_file_location('installer', SOURCE/'installer.py')
core = importlib.util.module_from_spec(spec)
spec.loader.exec_module(core)


allocated=set()


def port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        number=sock.getsockname()[1]
    if number in allocated:
        return port()
    allocated.add(number)
    return number


def ready(number, process):
    deadline = time.monotonic()+8
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError('Xray exited while starting')
        try:
            with socket.create_connection(('127.0.0.1',number),timeout=.2):
                return
        except OSError:
            time.sleep(.05)
    raise RuntimeError('Xray did not listen')


class TLSHandler(socketserver.BaseRequestHandler):
    def handle(self):
        self.server.hits += 1
        self.request.settimeout(2)
        try:
            with self.server.context.wrap_socket(self.request,server_side=True) as tls:
                tls.recv(4096)
        except OSError:
            pass


class TLSServer(socketserver.ThreadingMixIn,socketserver.TCPServer):
    daemon_threads=True
    allow_reuse_address=True


class HTTPHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def do_GET(self):
        self.server.hits += 1
        payload=b'loho-guard-roundtrip'
        self.send_response(200)
        self.send_header('Content-Length',str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def main():
    with tempfile.TemporaryDirectory(prefix='loho-reality-test-') as temporary:
        work=Path(temporary)
        subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1',
                        '-keyout',str(work/'key.pem'),'-out',str(work/'cert.pem'),
                        '-subj','/CN=target.example.net','-addext','subjectAltName=DNS:target.example.net'],
                       check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        tls=TLSServer(('127.0.0.1',0),TLSHandler)
        tls.hits=0
        tls.context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.context.minimum_version=ssl.TLSVersion.TLSv1_3
        tls.context.set_alpn_protocols(['h2'])
        tls.context.load_cert_chain(str(work/'cert.pem'),str(work/'key.pem'))
        http_fixture=http.server.ThreadingHTTPServer(('127.0.0.1',0),HTTPHandler)
        http_fixture.hits=0
        for server in (tls,http_fixture):
            threading.Thread(target=server.serve_forever,daemon=True).start()
        processes=[]
        outputs=[]
        try:
            key=subprocess.check_output([str(XRAY),'x25519'],text=True)
            private=re.search(r'^PrivateKey: (\S+)',key,re.M)[1]
            public=re.search(r'^Password \(PublicKey\): (\S+)',key,re.M)[1]
            settings={'domain':'node.example.net','port':5000,'api_endpoint':'127.0.0.1:'+str(port()),
                      'reality':{'port':port(),'local_port':port(),'target':'127.0.0.1:'+str(tls.server_address[1]),
                                 'sni':'target.example.net','path':'/test-xhttp/',
                                 'short_id':'0123456789abcdef','inbound_tag':'loho-node-reality'}}
            client={'id':'92456827-6480-4ba4-b7ba-d20d10e31813','email':'ADMIN','level':0}
            server_config=core.xray_config(settings,[client],private)
            server_config['log'].update(access=str(work/'access.log'),error=str(work/'error.log'))
            # Never expose a test credential or fixture outside this machine.
            server_config['inbounds'][0]['listen']='127.0.0.1'
            # The positive test uses a synthetic public destination, redirected
            # to our local HTTP fixture. The production private-IP rule remains.
            # Xray also blocks loopback after a freedom redirect by default.
            # Authorize this one test listener on the fixture outbound only.
            fixture_port=http_fixture.server_address[1]
            server_config['outbounds'][0]['settings']={
                'redirect':'127.0.0.1:'+str(fixture_port),
                'finalRules':[{'action':'allow','network':'tcp','ip':['127.0.0.1/32'],'port':fixture_port}]}
            env=dict(os.environ,XRAY_LOCATION_ASSET=str(XRAY.parent),GODEBUG='multipathtcp=0')
            def launch(name,config):
                path=work/(name+'.json')
                path.write_text(json.dumps(config))
                subprocess.run([str(XRAY),'run','-test','-config',str(path)],env=env,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
                output=(work/(name+'.log')).open('w+')
                outputs.append(output)
                process=subprocess.Popen([str(XRAY),'run','-config',str(path)],env=env,stdout=output,stderr=subprocess.STDOUT)
                processes.append(process)
                return process
            server=launch('server',server_config)
            external=settings['reality']['port']
            ready(external,server)
            # REALITY opens background TLS probes when its listener starts.
            # Let those settle before counting rejected connections.
            for _ in range(30):
                hits=tls.hits
                time.sleep(.25)
                if tls.hits==hits and hits:
                    break

            # Alternate / suffix SNI and no SNI must not reach even the target's
            # TCP listener; no TLS verification bypass is used by real clients.
            context=ssl.create_default_context(cafile=str(work/'cert.pem'))
            context.check_hostname=False  # send any name, including no SNI
            for sni in ('other.example.net','target.example.net.evil.test','sub.target.example.net',None):
                before=tls.hits
                try:
                    with socket.create_connection(('127.0.0.1',external),timeout=4) as sock:
                        with context.wrap_socket(sock,server_hostname=sni):
                            raise AssertionError('unexpected hostile TLS success')
                except OSError:
                    pass
                time.sleep(.1)
                assert tls.hits==before, (sni,tls.hits,before)
            before=tls.hits
            with socket.create_connection(('127.0.0.1',external),timeout=4) as sock:
                sock.sendall(b'GET / HTTP/1.1\r\nHost: target.example.net\r\n\r\n')
                try: sock.recv(1024)
                except OSError: pass
            assert tls.hits==before
            access=(work/'access.log').read_text()
            assert access.count('[loho-reality-guard -> block]')>=5,access
            assert 'loho-reality-pass' not in access,access
            print('PASS: other/suffix/subdomain/no SNI and plain HTTP never reached the target')

            # Matching SNI alone is not an authenticated proxy session.
            context.check_hostname=True
            with socket.create_connection(('127.0.0.1',external),timeout=4) as sock:
                with context.wrap_socket(sock,server_hostname='target.example.net') as connection:
                    connection.sendall(b'GET / HTTP/1.0\r\n\r\n')
            assert tls.hits>before and http_fixture.hits==0
            assert 'email: ADMIN' not in (work/'access.log').read_text()
            print('PASS: unauthenticated matching SNI reaches only the configured TLS fixture')

            # A real client authenticates using its public-key material.
            socks=port()
            client_config={'log':{'loglevel':'warning'},
                'inbounds':[{'listen':'127.0.0.1','port':socks,'protocol':'socks','settings':{'auth':'noauth'}}],
                'outbounds':[{'protocol':'vless','sendThrough':'127.0.0.2',
                    'settings':{'vnext':[{'address':'127.0.0.1','port':external,
                                        'users':[{'id':client['id'],'encryption':'none'}]}]},
                    'streamSettings':{'network':'xhttp','security':'reality',
                        'xhttpSettings':{'path':settings['reality']['path'],'mode':'packet-up'},
                        'realitySettings':{'serverName':'target.example.net','fingerprint':'chrome',
                                           'password':public,'shortId':'0123456789abcdef'}}}]}
            process=launch('client',client_config)
            ready(socks,process)
            def request(url):
                return subprocess.run(['curl','--silent','--show-error','--fail','--noproxy','',
                    '--proxy','socks5h://127.0.0.1:'+str(socks),'--connect-timeout','4','--max-time','12',url],
                    text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=15)
            response=request('http://8.8.8.8/')
            if response.returncode or response.stdout!='loho-guard-roundtrip':
                raise RuntimeError('real client round trip failed: '+response.stderr)
            log=(work/'access.log').read_text()
            assert re.search(r'from 127\.0\.0\.2:\d+ accepted tcp:8\.8\.8\.8:80 .*email: ADMIN',log),log
            print('PASS: REALITY XHTTP authenticated round trip; original client IP retained')

            traffic_spec=importlib.util.spec_from_file_location('traffic',SOURCE/'traffic.py')
            traffic=importlib.util.module_from_spec(traffic_spec)
            traffic_spec.loader.exec_module(traffic)
            traffic.XRAY=str(XRAY)
            totals=traffic.query(settings['api_endpoint'])
            assert list(totals)==['ADMIN'] and totals['ADMIN']['downlink']>0 and totals['ADMIN']['uplink']>0,totals
            print('PASS: dashboard receives both traffic counters for the single account')

            count=http_fixture.hits
            response=request('http://127.0.0.1:'+str(http_fixture.server_address[1])+'/')
            assert response.returncode!=0 and http_fixture.hits==count
            print('PASS: authenticated users cannot reach private-IP services')
        except BaseException:
            for name in ('server.log','client.log','error.log','access.log'):
                path=work/name
                if path.exists(): print(name+':\n'+path.read_text()[-5000:],file=sys.stderr)
            raise
        finally:
            for process in processes:
                process.terminate()
            for process in processes:
                try: process.wait(timeout=5)
                except subprocess.TimeoutExpired: process.kill();process.wait()
            for output in outputs: output.close()
            for server in (tls,http_fixture): server.shutdown();server.server_close()


if __name__=='__main__':
    main()
