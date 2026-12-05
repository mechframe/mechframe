// The browser's PUT of one file straight to the bucket, on the ticket downloads'
// server signed (`kernel.uploads`): its bytes told to `sent` as they go, as media's do.

/** Why an upload stopped, in words for the dialog. */
export class UploadStopped extends Error {}

export function putFile(url: string, headers: Record<string, string>, file: Blob, sent: (bytes: number) => void, signal: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    const abort = () => {
      request.abort();
    };
    request.open("PUT", url);
    for (const [name, value] of Object.entries(headers)) request.setRequestHeader(name, value);
    request.upload.onprogress = (event) => {
      sent(event.loaded);
    };
    request.onload = () => {
      signal.removeEventListener("abort", abort);
      if (request.status >= 200 && request.status < 300) {
        sent(file.size);
        resolve();
      } else reject(new UploadStopped("The bucket didn't take the file. Try again."));
    };
    request.onerror = () => {
      signal.removeEventListener("abort", abort);
      reject(new UploadStopped("The upload stopped before it finished. Check the connection and try again."));
    };
    request.onabort = () => {
      reject(new DOMException("The upload was cancelled.", "AbortError"));
    };
    if (signal.aborted) {
      reject(new DOMException("The upload was cancelled.", "AbortError"));
      return;
    }
    signal.addEventListener("abort", abort, { once: true });
    request.send(file);
  });
}
