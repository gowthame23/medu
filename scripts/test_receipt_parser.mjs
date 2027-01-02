import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import ts from "typescript";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const receiptPath = path.resolve(__dirname, "..", "src", "lib", "receipt.ts");

const source = fs.readFileSync(receiptPath, "utf8");
const { outputText } = ts.transpileModule(source, {
  compilerOptions: {
    module: ts.ModuleKind.CommonJS,
    target: ts.ScriptTarget.ES2020,
    esModuleInterop: true,
  },
});

const moduleObj = { exports: {} };
vm.runInNewContext(outputText, {
  exports: moduleObj.exports,
  module: moduleObj,
  Date,
});
const { parseReceiptText } = moduleObj.exports;

function expectParsed(actual, expected, msg) {
  assert.equal(actual.amount, expected.amount, msg);
  assert.equal(actual.date, expected.date, msg);
  assert.equal(actual.reference, expected.reference, msg);
}

// 1. Google Pay / UPI payment receipt (anonymized sample)
const gpay = parseReceiptText(`
Paid ₹649.00
To Netflix India
02 Jan 2027, 09:41 AM
UPI transaction ID: 400219847561
`);
expectParsed(gpay, {
  amount: "649.00",
  date: "2027-01-02",
  reference: "400219847561",
});

// 2. Electricity / BBPS confirmation SMS (anonymized sample)
const bescom = parseReceiptText(
  "Thank you! Payment of Rs. 2,450.50 received on 15/12/2026 towards BESCOM Electricity. Ref No: BBPS9876543210.",
);
expectParsed(bescom, {
  amount: "2450.50",
  date: "2026-12-15",
  reference: "BBPS9876543210",
});

// 3. Bank card / fiber alert SMS (anonymized sample)
const bankSms = parseReceiptText(
  "INR 1,199.00 debited from A/c **1234 on 2027-01-05 for Airtel Fiber. Txn ID: UTR77201938475.",
);
expectParsed(bankSms, {
  amount: "1199.00",
  date: "2027-01-05",
  reference: "UTR77201938475",
});

// 4. Utility email style (month name date + Order ID)
const utilityEmail = parseReceiptText(`
Amount Paid: ₹999
Payment Date: Jan 10, 2027
Order ID: ACT-2027-009182
`);
expectParsed(utilityEmail, {
  amount: "999.00",
  date: "2027-01-10",
  reference: "ACT-2027-009182",
});

// 5. Unclear / casual text must fill nothing
for (const unclear of [
  "",
  "   ",
  "paid mom yesterday for groceries",
  "Reference: pending confirmation soon",
  "INR 0.00 refunded on 31/02/2027",
]) {
  expectParsed(
    parseReceiptText(unclear),
    { amount: null, date: null, reference: null },
    `Expected all nulls for unclear input: ${unclear}`,
  );
}

for (const [text, time] of [
  ["2 Jan 2027, 10:32 AM", "10:32"],
  ["Paid at 9:05 pm", "21:05"],
  ["12:10 am", "00:10"],
  ["Time 23:45:10", "23:45"],
  ["no time here 02-01-2027", null],
]) {
  const got = parseReceiptText(text).time;
  if (got !== time) throw new Error(`time for "${text}": ${got}, expected ${time}`);
}

console.log("ALL_RECEIPT_PARSER_TESTS_PASSED");
