import { useState } from 'react';

/** How you like the contract list. A display choice, so it stays in this browser. */
export const ORDERS = ['rooms', 'areas', 'topics'] as const;
export type ListOrder = (typeof ORDERS)[number];
export const ORDER_KEY = 'prisma.contracts.order.v1';

function load(): ListOrder {
  try {
    const value = localStorage.getItem(ORDER_KEY) as ListOrder;
    return ORDERS.includes(value) ? value : 'rooms';
  } catch { return 'rooms'; }
}

export function useListOrder(): [ListOrder, (next: ListOrder) => void] {
  const [order, setOrder] = useState(load);
  return [order, next => {
    setOrder(next);
    try { localStorage.setItem(ORDER_KEY, next); } catch { /* a blocked store keeps the choice until reload */ }
  }];
}
