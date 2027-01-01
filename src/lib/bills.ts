import { api, BillRadarItem } from "@/lib/api";

/** Every bill, page by page. The server returns at most 200 at a time. */
async function listAll(
  page: (limit: number, offset: number) => Promise<BillRadarItem[]>,
) {
  const bills: BillRadarItem[] = [];
  for (;;) {
    const next = await page(200, bills.length);
    bills.push(...next);
    if (next.length < 200) return bills;
  }
}

export const listAllPersonalBills = () => listAll(api.bills.listPersonal);

export const listAllFamilyBills = (familyId: string) =>
  listAll((limit, offset) => api.families.listBills(familyId, limit, offset));
