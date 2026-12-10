import { useEffect, useRef, useState } from 'react';
import {
  Alert,
  Button,
  DatePicker,
  Form,
  Input,
  InputNumber,
  Modal,
  Radio,
  Select,
  Space,
} from 'antd';
import {
  INBOUND_PRESETS,
  PRESET_FALLBACK,
  applyPresetSecrets,
  type InboundPreset,
} from '@/lib/xray/inbound-presets';
import { rawInboundToFormValues, formValuesToWirePayload } from '@/lib/xray/inbound-form-adapter';
import { HttpUtil } from '@/utils';
import { InboundFormSchema } from '@/schemas/forms/inbound-form';
import type { SubSettings } from './useInbounds';

export default function QuickLocal({
  open,
  onClose,
  onCreated,
  sub,
}: {
  open: boolean;
  onClose: () => void;
  onCreated: () => void;
  sub: SubSettings;
}) {
  const [id, select] = useState(INBOUND_PRESETS[0].id);
  const [remark, name] = useState(''),
    [domain, host] = useState(''),
    [cert, paths] = useState({ certFile: '', keyFile: '' });
  const [subId, subscription] = useState(''),
    [busy, working] = useState(false),
    [feedback, say] = useState('');
  const [total, quota] = useState(0),
    [expiry, expires] = useState(0),
    [trafficReset, reset] = useState('never');
  const lock = useRef(false);
  useEffect(() => {
    if (!open) return;
    let alive = true;
    void Promise.all([
      HttpUtil.post('/panel/api/setting/all'),
      HttpUtil.get('/panel/api/inbounds/personalSubscription'),
    ])
      .then(([conf, key]) => {
        if (!alive) return;
        if (!conf?.success || !key?.success) {
          say(conf?.msg || key?.msg || '读取面板设置失败，请重新打开。');
          return;
        }
        const s = conf.obj as { webCertFile?: string; webKeyFile?: string; webDomain?: string };
        paths({ certFile: s.webCertFile || '', keyFile: s.webKeyFile || '' });
        host(s.webDomain || window.location.hostname);
        subscription(String(key.obj));
      })
      .catch(() => {
        if (alive) say('读取面板设置失败，请重新打开。');
      });
    return () => {
      alive = false;
    };
  }, [open]);
  const hasCert = !!(cert.certFile && cert.keyFile && domain.trim());
  const run = async (all: boolean) => {
    if (lock.current || !subId) return;
    lock.current = true;
    working(true);
    say('');
    const todo = all
      ? INBOUND_PRESETS.filter((p) => !p.needsDomain || hasCert)
      : INBOUND_PRESETS.filter((p) => p.id === id);
    const done: string[] = [];
    try {
      for (const preset of todo) {
        if (preset.needsDomain && !hasCert) throw Error('请先在面板设置中配置域名证书和私钥。');
        const keys: { realityPrivateKey?: string; realityPublicKey?: string } = {};
        if (preset.needsRealityKeys) {
          const msg = await HttpUtil.get('/panel/api/server/getNewX25519Cert');
          const k = msg?.obj as { privateKey?: string; publicKey?: string } | undefined;
          if (!msg?.success || !k?.privateKey || !k.publicKey)
            throw Error(msg?.msg || '无法生成 Reality 密钥');
          keys.realityPrivateKey = k.privateKey;
          keys.realityPublicKey = k.publicKey;
        }
        const row = applyPresetSecrets(preset.build(domain), { ...keys, ...cert, domain, subId });
        row.remark = [remark.trim(), title(preset)].filter(Boolean).join(' · ');
        row.enable = true;
        row.total = Math.round(total * 1024 ** 3);
        row.expiryTime = expiry;
        row.trafficReset = trafficReset;
        const values = InboundFormSchema.safeParse(rawInboundToFormValues(row));
        if (!values.success)
          throw Error(
            `配置未通过检查：${values.error.issues.map((i) => i.path.join('.')).join('、')}`,
          );
        const payload = formValuesToWirePayload(values.data);
        const saved = await HttpUtil.post('/panel/api/inbounds/add', payload, { silent: true });
        if (!saved?.success) throw Error(`${title(preset)}：${saved?.msg || '创建失败'}`);
        done.push(title(preset));
      }
      say(`已创建：${done.join('、')}。`);
    } catch (e) {
      say(
        `${done.length ? '已创建：' + done.join('、') + '。' : ''}${e instanceof Error ? e.message : '操作失败'}`,
      );
    } finally {
      if (done.length) onCreated();
      lock.current = false;
      working(false);
    }
  };
  return (
    <Modal
      title="本机快速创建"
      open={open}
      onCancel={() => {
        if (!busy) onClose();
      }}
      footer={null}
      destroyOnHidden
    >
      <Form layout="vertical">
        <Form.Item htmlFor="quick-field-1" label="协议模板">
          <Radio.Group
            id="quick-field-1"
            value={id}
            onChange={(e) => select(e.target.value)}
            options={INBOUND_PRESETS.map((p) => ({ value: p.id, label: title(p) }))}
          />
        </Form.Item>
        <Form.Item htmlFor="quick-field-2" label="备注">
          <Input
            id="quick-field-2"
            value={remark}
            onChange={(e) => name(e.target.value)}
            maxLength={80}
          />
        </Form.Item>
        <Space wrap>
          <Form.Item htmlFor="quick-field-3" label="总流量（GiB，0 不限）">
            <InputNumber id="quick-field-3" min={0} value={total} onChange={(v) => quota(v ?? 0)} />
          </Form.Item>
          <Form.Item htmlFor="quick-field-4" label="流量重置">
            <Select
              id="quick-field-4"
              style={{ width: 100 }}
              value={trafficReset}
              onChange={reset}
              options={['never', 'hourly', 'daily', 'weekly', 'monthly'].map((value, i) => ({
                value,
                label: ['不重置', '每小时', '每天', '每周', '每月'][i],
              }))}
            />
          </Form.Item>
          <Form.Item htmlFor="quick-field-5" label="到期时间（可留空）">
            <DatePicker id="quick-field-5" showTime onChange={(d) => expires(d?.valueOf() ?? 0)} />
          </Form.Item>
        </Space>
        <Form.Item htmlFor="quick-field-6" label="TLS 域名（使用本机面板证书）">
          <Input id="quick-field-6" value={domain} onChange={(e) => host(e.target.value)} />
        </Form.Item>
        <Form.Item htmlFor="quick-field-7" label="统一订阅">
          <Input.Password
            id="quick-field-7"
            readOnly
            autoComplete="off"
            value={sub.enable && sub.subURI && subId ? sub.subURI + subId : ''}
            placeholder={sub.enable ? '正在读取订阅地址' : '订阅服务未开启；开启后可使用同一链接'}
          />
        </Form.Item>
        <Space wrap>
          <Button disabled={!subId} loading={busy} type="primary" onClick={() => void run(false)}>
            创建所选模板
          </Button>
          <Button disabled={!subId || busy} onClick={() => void run(true)}>
            创建全部可用模板（{hasCert ? 5 : 2}）
          </Button>
        </Space>
      </Form>
      {feedback && <Alert style={{ marginTop: 16 }} title={feedback} />}
    </Modal>
  );
}
function title(p: InboundPreset) {
  return PRESET_FALLBACK[p.id].title;
}
