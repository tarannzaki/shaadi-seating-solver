// Where the solver lives. On your own PC it is local_server.py.
// Online it is the AWS Lambda Function URL: paste it between the quotes.
const LAMBDA_URL = "";

const onThisPc = ["localhost", "127.0.0.1"].includes(location.hostname);
export const API_URL = onThisPc ? "/" : LAMBDA_URL;
