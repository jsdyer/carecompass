// Use integer cents. Only the ordinary, full-time monthly schedule is modelled.
export function split(fee, count, maximum, floor) {
  if (![fee,count,maximum,floor].every(Number.isSafeInteger) ||
      floor<0 || maximum<0 || fee<floor || count<1 || !Number.isSafeInteger(fee*count)) return null;
  const reduction=Math.min(maximum,fee-floor);
  return {total:fee*count, reduction, due:fee-reduction,
          program:reduction*count, families:(fee-reduction)*count};
}
