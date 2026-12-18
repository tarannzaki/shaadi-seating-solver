// Where the solver lives. On your own PC it is local_server.py.
// Online it is the AWS Lambda Function URL: paste it between the quotes.
const LAMBDA_URL = "https://vxbrofbyioltdlbkou656d75sq0esbqt.lambda-url.ap-south-1.on.aws/";

const onThisPc = ["localhost", "127.0.0.1"].includes(location.hostname);
export const API_URL = onThisPc ? "/" : LAMBDA_URL;
