export const CLI_COMMAND_NAME = "knowlens";
export const CLI_PROCESS_NAME = "knowlens-cli";

interface ProcessTitleTarget {
  title: string;
}

export const setCliProcessTitle = (
  target: ProcessTitleTarget = process,
): void => {
  target.title = CLI_PROCESS_NAME;
};
