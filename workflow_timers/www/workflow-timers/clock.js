import { DAYS, parseTime, localDate } from './model.js?v=1.2.4';

export const hm = (m) => [Math.floor(m / 60), m % 60].map((n) => String(n).padStart(2, '0')).join(':');
export function clockIn(zone, now = new Date()) {
  const format = new Intl.DateTimeFormat('en-GB', {
    timeZone: zone,
    hourCycle: 'h23',
    hour: '2-digit',
    minute: '2-digit',
  });
  const minutes = (date) => {
    const [h, m] = format.format(date).split(':').map(Number);
    return h * 60 + m;
  };
  const today = localDate(zone, now);
  return {
    zone,
    today,
    now: minutes(now),
    minutes,
    weekday: DAYS[(new Date(today + 'T12:00Z').getUTCDay() + 6) % 7],
  };
}
export function scheduledToday(s, clock) {
  if ((s.start_date && s.start_date > clock.today) || (s.end_date && s.end_date < clock.today)) return false;
  const days = s.weekdays || [];
  return days.includes('daily') || days.includes(clock.weekday);
}
// A solar timestamp already includes the offset. Use sun.sun only as a fallback.
// Future events are approximate and must never be used to operate a device.
export function position(s, i, clock, sun) {
  const value = s.timeslots?.[i]?.start;
  if (!value) return {};
  const data = parseTime(value);
  if (data.mode === 'time') {
    if (!/^([01]\d|2[0-3]):[0-5]\d/.test(value)) return {};
    return { minute: Number(value.slice(0, 2)) * 60 + Number(value.slice(3, 5)) };
  }
  const stamp = s.timestamps?.[i],
    fallback = sun?.[data.mode === 'sunrise' ? 'next_rising' : 'next_setting'];
  const fromSchedule = stamp && Number.isFinite(Date.parse(stamp));
  const time = fromSchedule ? stamp : fallback;
  if (!time || !Number.isFinite(Date.parse(time))) return {};
  const date = new Date(Date.parse(time) + (fromSchedule ? 0 : data.offset * 60000));
  return { minute: clock.minutes(date), estimate: localDate(clock.zone, date) !== clock.today };
}
export function intervals(start, end) {
  if (start == null || end == null || start === end) return [];
  return start < end
    ? [[start, end]]
    : [
        [0, end],
        [start, 1440],
      ].filter(([a, b]) => b > a);
}
