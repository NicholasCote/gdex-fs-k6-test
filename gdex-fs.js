// Ramp concurrent downloads against gdex-fs to find peak aggregate throughput.
// Each VU downloads random files from files.txt back to back.
import http from 'k6/http';
import { check } from 'k6';
import { SharedArray } from 'k6/data';

const BASE = __ENV.BASE_URL || 'https://gdex-fs.k8s.ucar.edu';
// Optional: connect to this IP instead of resolving BASE's hostname (e.g. a Traefik node's
// NodePort, or a VIP not yet in DNS). TLS SNI, certificate check and Host header still use the hostname.
const TARGET_IP = __ENV.TARGET_IP;
// File list (one path per line), a key of the script ConfigMap.
const FILE_LIST = __ENV.FILE_LIST || './files.txt';
const files = new SharedArray('files', () =>
  open(FILE_LIST).split('\n').map((s) => s.trim()).filter(Boolean));

// VU targets are totals across all runner pods.
const steps = (__ENV.STEPS || '4,8,16,32,64').split(',').map(Number);
const hold = __ENV.HOLD || '5m';
const stages = steps.flatMap((t) => [{ duration: '1m', target: t }, { duration: hold, target: t }]);
stages.push({ duration: '1m', target: 0 });

export const options = {
  discardResponseBodies: true,   // never buffer file contents in the runner
  hosts: TARGET_IP ? { [BASE.replace(/^https?:\/\//, '').split(/[:/]/)[0]]: TARGET_IP } : {},
  scenarios: {
    ramp: { executor: 'ramping-vus', startVUs: 0, stages, gracefulRampDown: '2m' },
  },
};

export default function () {
  const path = files[Math.floor(Math.random() * files.length)];
  const res = http.get(`${BASE}${path}`, { timeout: '30m' });
  check(res, { 'status 200': (r) => r.status === 200 });
}