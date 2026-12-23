// media's offer in `refs.upload` (decision 0081; the video contract §2 D):
// "Upload a video" where a module that points adds `media.video`, featured's
// picker. One file goes through the same checks and straight-to-the-bucket
// upload as Media's Video tab, and a refusal comes back as an ApiProblem whose
// words go on the file's row. A video is ready once it's made, so there's no
// `readiness`.
import { ApiProblem, type RefUploader } from "@/kernel";

import { VideoRefused, uploadVideo } from "./videos";

const uploader: RefUploader = {
  async upload(file, sent, signal, waiting) {
    try {
      const video = await uploadVideo(file, sent, signal, undefined, waiting);
      return { id: video.id, title: video.title };
    } catch (error) {
      if (error instanceof VideoRefused) {
        throw new ApiProblem({
          type: "urn:mechframe:problem:media.video_refused",
          title: "Not uploaded",
          status: 422,
          detail: error.message,
          code: "media.video_refused",
        });
      }
      throw error;
    }
  },
};

export default uploader;
