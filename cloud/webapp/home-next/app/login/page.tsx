'use client';
import { motion } from 'framer-motion';
import { ArrowRight, Zap } from 'lucide-react';
import { useRouter } from 'next/navigation';
import { useEffect, useState } from 'react';
import { Backdrop } from '@/components/Backdrop';
import { api } from '@/lib/api';

export default function Login() {
  const router = useRouter();
  const [u, setU] = useState('');
  const [p, setP] = useState('');
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => { api.me().then(r => r.account && router.replace('/')).catch(() => {}); }, [router]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!u.trim() || !p) return setErr('Vui lòng nhập đầy đủ tên đăng nhập và mật khẩu.');
    setBusy(true); setErr(null);
    try { await api.login(u.trim(), p); router.replace('/'); }
    catch (e) { setErr((e as Error).message); setBusy(false); }
  }

  const field = 'mt-1.5 w-full rounded-2xl border border-ink/10 bg-white/85 px-4 py-3.5 text-[15px] text-ink placeholder:text-ink-3 focus:border-warm focus:outline-none';
  return (
    <main className="grid min-h-screen lg:grid-cols-[1.15fr_1fr]">
      <Backdrop />
      <section className="flex flex-col justify-between p-8 sm:p-12">
        <div className="flex items-center gap-3 text-white">
          <span className="grid h-10 w-10 place-items-center rounded-2xl bg-warm/90"><Zap size={19} /></span>
          <span className="text-lg font-semibold tracking-tight">Điện nhà tôi</span>
        </div>
        <div className="my-16 max-w-xl lg:my-0">
          <h1 className="text-[40px] font-semibold leading-[1.08] tracking-[-0.03em] text-white sm:text-[56px]">
            Biết tiền điện đi đâu, trước khi hoá đơn về.
          </h1>
          <p className="mt-5 max-w-md text-[15px] leading-relaxed text-white/70">
            Từng ổ cắm trong nhà được đo liên tục. Bạn thấy thiết bị nào đang tốn điện, còn bao nhiêu kWh nữa thì
            sang bậc giá mới, và được báo khi công suất vượt ngưỡng bạn đặt. Mất mạng thì số đo được giữ ở nhà và gửi bù khi có mạng lại.
          </p>
        </div>
        <dl className="hidden grid-cols-3 gap-6 border-t border-white/15 pt-6 text-white sm:grid">
          {[['30 phút', 'chi tiết từng thiết bị'], ['6 bậc', 'giá EVN tính luỹ tiến'], ['0%', 'mất dữ liệu khi đứt mạng']].map(([k, v]) => (
            <div key={k}><dt className="text-2xl font-semibold tracking-tight">{k}</dt><dd className="mt-1 text-xs text-white/60">{v}</dd></div>
          ))}
        </dl>
      </section>

      <section className="flex items-center justify-center p-4 pb-12 sm:p-10">
        <motion.form onSubmit={submit} noValidate initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }}
          transition={{ type: 'spring', stiffness: 260, damping: 28 }}
          className="glass w-full max-w-md p-8 sm:p-10">
          <h2 className="text-2xl font-semibold tracking-tight text-ink">Đăng nhập</h2>
          <p className="mt-1 text-sm text-ink-3">Xem tiền điện và thiết bị của gia đình bạn.</p>
          <div className="mt-7 space-y-4">
            <label className="block text-sm font-medium text-ink">Tên đăng nhập
              <input className={field} value={u} onChange={e => setU(e.target.value)} autoComplete="username" />
            </label>
            <label className="block text-sm font-medium text-ink">Mật khẩu
              <input className={field} type="password" value={p} onChange={e => setP(e.target.value)} autoComplete="current-password" />
            </label>
          </div>
          {err && <p role="alert" className="mt-4 text-sm text-bad">{err}</p>}
          <button type="submit" disabled={busy}
            className="focus-ring group mt-7 flex w-full items-center justify-center gap-2 rounded-full bg-ink py-3.5 text-[15px] font-semibold text-white transition hover:bg-[#1a2140] disabled:opacity-60">
            {busy ? 'Đang đăng nhập…' : 'Đăng nhập'}
            <ArrowRight size={17} className="transition-transform group-hover:translate-x-0.5" />
          </button>
          <p className="mt-6 text-xs leading-relaxed text-ink-3">Chưa có tài khoản? Liên hệ đơn vị lắp đặt thiết bị đo trong nhà bạn.</p>
        </motion.form>
      </section>
    </main>
  );
}
