export function validSetupEmail(value: string): boolean {
  const address = value.trim();
  const [local] = address.split("@");
  return address.length <= 254 && local.length <= 64 && !local.startsWith(".") && !local.endsWith(".")
    && !local.includes("..") && /^[\w.!#$%&'*+/=?^`{|}~-]+@(?:[a-z\d](?:[a-z\d-]{0,61}[a-z\d])?\.)+[a-z\d](?:[a-z\d-]{0,61}[a-z\d])?$/i.test(address);
}

export function emailSetupCode(value: string): string {
  return value.replace(/[^0-9]/g, "").slice(0, 6);
}
