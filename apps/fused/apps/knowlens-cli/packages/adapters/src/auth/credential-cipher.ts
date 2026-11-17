import {
  createLegacyCredentialCipher,
  type CredentialCipher,
} from "@knowlens/shared/credential-security";
export type KnowLensCredentialCipher = CredentialCipher;
export interface KnowLensCredentialCipherOptions {
  env?: Record<string, string | undefined>;
}
/** 仅兼容旧格式；正式凭据仓库默认使用系统安全存储。 */
export function createKnowLensCredentialCipher(options: KnowLensCredentialCipherOptions = {}) {
  return createLegacyCredentialCipher(options.env);
}
export function isEncryptedKnowLensCredentialValue(value: string): boolean {
  return value.startsWith("enc:");
}
