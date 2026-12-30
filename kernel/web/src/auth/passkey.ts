/**
 * Passkeys in the browser (decision 0028; docs/contracts/auth-api.md,
 * "Passkeys"). The server's options are WebAuthn's JSON, bytes in base64url;
 * the browser's API takes and gives `ArrayBuffer`s. These turn one into the
 * other, and send back only the fields the server reads.
 *
 * `passkeysWork()` says whether this browser can make or use one at all;
 * a screen hides its passkey buttons when it can't. A person who closes the
 * browser's own prompt gets `PasskeyCancelled`, which a screen meets with
 * nothing said: they chose not to. A browser that refuses before anyone could
 * have, on a device with no PIN, fingerprint or face set up, say, gives
 * `PasskeyRefused`, and the screen says so (`words.ts`).
 */
import type { components } from "../api/schema";

type Schemas = components["schemas"];
export type RequestOptions = Schemas["RequestOptions"];
export type CreationOptions = Schemas["CreationOptions"];
export type AssertionCredential = Schemas["AssertionCredential"];
export type RegistrationCredential = Schemas["RegistrationCredential"];

/** The person closed the browser's prompt, or it timed out: nothing to tell them. */
export class PasskeyCancelled extends Error {
  constructor() {
    super("The passkey prompt was closed.");
    this.name = "PasskeyCancelled";
  }
}

/** The browser refused at once, so nobody was asked: something's in the way, and the browser never says what. */
export class PasskeyRefused extends Error {
  constructor() {
    super("The browser refused the passkey before it could ask.");
    this.name = "PasskeyRefused";
  }
}

export function passkeysWork(): boolean {
  return typeof window !== "undefined" && typeof window.PublicKeyCredential === "function" && Boolean(navigator.credentials);
}

export function fromBase64url(text: string): ArrayBuffer {
  const base64 = text.replace(/-/g, "+").replace(/_/g, "/").padEnd(Math.ceil(text.length / 4) * 4, "=");
  const binary = atob(base64);
  const bytes = new Uint8Array(binary.length);
  for (let at = 0; at < binary.length; at += 1) bytes[at] = binary.charCodeAt(at);
  return bytes.buffer;
}

export function toBase64url(buffer: ArrayBuffer | ArrayBufferView): string {
  const bytes = buffer instanceof ArrayBuffer ? new Uint8Array(buffer) : new Uint8Array(buffer.buffer, buffer.byteOffset, buffer.byteLength);
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

type Descriptor = Schemas["CredentialDescriptor"];

function descriptor(given: Descriptor): PublicKeyCredentialDescriptor {
  return {
    type: "public-key",
    id: fromBase64url(given.id),
    ...(given.transports ? { transports: given.transports as AuthenticatorTransport[] } : {}),
  };
}

/** A closed prompt, a timeout or a refusal (NotAllowedError), or one already open (AbortError). */
function stopped(error: unknown): boolean {
  return error instanceof DOMException && (error.name === "NotAllowedError" || error.name === "AbortError");
}

/**
 * In milliseconds: hardly anyone sees a prompt drawn and closes it in less. WebAuthn gives a refusal and a closed
 * prompt the same error on purpose, so that a page can't learn what the device holds, and time is all that tells them
 * apart. Chromium refuses in about 10; a password manager's extension that has to wake up first takes longer. So the
 * line is a guess: someone quicker than it reads words they didn't need, and a slower refusal still says nothing,
 * which is the worse of the two (CodeRabbit on #361).
 */
const AT_ONCE = 1000;

/** What `ask` gives, or why there's none: the person's call, or the browser's own. */
async function asked(ask: () => Promise<Credential | null>): Promise<PublicKeyCredential> {
  const from = performance.now();
  const none = () => (performance.now() - from < AT_ONCE ? new PasskeyRefused() : new PasskeyCancelled());
  let given: Credential | null;
  try {
    given = await ask();
  } catch (error) {
    if (stopped(error)) throw none();
    throw error;
  }
  if (!(given instanceof PublicKeyCredential)) throw none();
  return given;
}

export function requestOptions(given: RequestOptions): PublicKeyCredentialRequestOptions {
  return {
    challenge: fromBase64url(given.challenge),
    ...(given.timeout ? { timeout: given.timeout } : {}),
    ...(given.rpId ? { rpId: given.rpId } : {}),
    ...(given.allowCredentials ? { allowCredentials: given.allowCredentials.map(descriptor) } : {}),
    ...(given.userVerification ? { userVerification: given.userVerification as UserVerificationRequirement } : {}),
  };
}

export function creationOptions(given: CreationOptions): PublicKeyCredentialCreationOptions {
  const selection = given.authenticatorSelection;
  return {
    rp: { name: given.rp.name, ...(given.rp.id ? { id: given.rp.id } : {}) },
    user: { id: fromBase64url(given.user.id), name: given.user.name, displayName: given.user.displayName },
    challenge: fromBase64url(given.challenge),
    pubKeyCredParams: given.pubKeyCredParams.map((param) => ({ type: "public-key", alg: param.alg })),
    ...(given.timeout ? { timeout: given.timeout } : {}),
    ...(given.excludeCredentials ? { excludeCredentials: given.excludeCredentials.map(descriptor) } : {}),
    ...(selection
      ? {
          authenticatorSelection: {
            ...(selection.authenticatorAttachment ? { authenticatorAttachment: selection.authenticatorAttachment as AuthenticatorAttachment } : {}),
            ...(selection.residentKey ? { residentKey: selection.residentKey as ResidentKeyRequirement } : {}),
            ...(selection.requireResidentKey !== undefined && selection.requireResidentKey !== null
              ? { requireResidentKey: selection.requireResidentKey }
              : {}),
            ...(selection.userVerification ? { userVerification: selection.userVerification as UserVerificationRequirement } : {}),
          },
        }
      : {}),
    ...(given.attestation ? { attestation: given.attestation as AttestationConveyancePreference } : {}),
  };
}

/** Asks the browser for a passkey the options allow, and gives it as the server reads it. */
export async function getPasskey(given: RequestOptions): Promise<AssertionCredential> {
  const found = await asked(() => navigator.credentials.get({ publicKey: requestOptions(given) }));
  const response = found.response as AuthenticatorAssertionResponse;
  return {
    id: found.id,
    rawId: toBase64url(found.rawId),
    type: "public-key",
    response: {
      clientDataJSON: toBase64url(response.clientDataJSON),
      authenticatorData: toBase64url(response.authenticatorData),
      signature: toBase64url(response.signature),
      userHandle: response.userHandle ? toBase64url(response.userHandle) : null,
    },
  };
}

/** Asks the browser to make a passkey, and gives it as the server reads it. */
export async function makePasskey(given: CreationOptions): Promise<RegistrationCredential> {
  const made = await asked(() => navigator.credentials.create({ publicKey: creationOptions(given) }));
  const response = made.response as AuthenticatorAttestationResponse;
  return {
    id: made.id,
    rawId: toBase64url(made.rawId),
    type: "public-key",
    response: {
      clientDataJSON: toBase64url(response.clientDataJSON),
      attestationObject: toBase64url(response.attestationObject),
      transports: typeof response.getTransports === "function" ? response.getTransports() : [],
    },
  };
}
