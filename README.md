## High Level Design
![pic](hld.png)

### Setup instructions
* Crete a python virtual env with Python 3.12
* Run ``pip install -r requirements.txt`` in the venv && inside the project root to install all the packages
* Install docker and make sure it is running . Install Mondo DB locally using the following command ``docker run -d -p 27017:27017 mongo:latest``
* Install ``node.js`` by following the instructions here https://nodejs.org/en/download
* Get Anthropic API key from the Anthropic console and set it as Env variable as follows ``export ANTHROPIC_API_KEY=<ANTHROPIC_API_KEY>``. You can use my API key `export ANTHROPIC_API_KEY=sk-ant-api03-mgETKk8ZW1eTSc6jmnjyXgcK8tW0oaipZfO7cgyNpHuGttjSNV90oVaOkUFajq4izo
GLaw_mU3p0_rDcPYNhCw-3W-afgAA`
* Run `` uvicorn cmdb_server:app --reload`` from inside `src/stl_labs_project` to start the server

### The High level design is as follows
The Main components of the systems are
* Mongo DB database. This database stores a collection of both the raw input data nad also the normalized data obtained
using Claude. 
* Mongo DB MCP server: I am using this server to search the DB using natural language queries
* Claude Model: I am using ``claude-sonnet-4-20250514`` for this project
* FastAPI: I have used Fast API to set the Restful APIs
* Uvicorn: I have used uvicorn to set up a high performant server
* Pydantic: I used Pydantic to enforce API payload integrity

### Assumptions
* This code only handles the Saas Okta and Physical hardware json data. Though it is extensible to other data types
* I have assumed that the input data structure of data is as shown in th exmaple. If there are any fields missing then
  then are set to null when normalized
* If AI normalization fails then we will not ingest that data in the DB. This will be critical in production. Therefore
  we need fallback strategies such as Human in the loop.
* If input data validation fails then we will not ingest the data into our DB.

### Design Choices
* Database: I have decided to use mongo DB here because of the below reasons
  * There are several sources of data and each of them will have its own format. The keys and values in the json 
    will differ from one other. In this case a SQL database is not suitable because we want schema flexibility. if we go
    with  a SQL database then for each tpe of data we will have to create a new table. This will quickly become a bottleneck
    and there will be an explosion in the numbed rof tables in our DB. Also, we don;t want to keep creating new tables
    in the DB at runtime or even offline when new data type logs come in. We need a DB where we can store any kind of
    data in a single table. In other words for this problem the schema on read DB are a better choice.
  * From looking at the data there did not seem to be complex one-to-many relations between the data from different sources
  Therefore here I have assumed that there isn't a need to robust support for complex joins.
  * Storing data in the document DB make sure that if in the future the format of raw logs changes then we don't have to
    worry about DB migration etc.
* API: In the ``POST /ingest`` API I have used query parameter to handle the data for different types. I dediced agasint
  using path parameters since the APIs will explde in number depending on the data type, and it will not scale. Having
  multiple API endpoints depending on the data type will make this like API versioning very hard in production
* Mongo DB MCP server: I used the Mogo DB MCP server to handle natural language queries rather then making Claude API call
  with the query to get the corresponding DB query and then fetch the results because I can use tools and the Claude can use
  tools in loop to get answers that are better.

### Request Flow
* When the user makes a ``POST /ingest`` call, we first take the raw data payload and validate that it is according to 
the structure expected for the given data type. In order to not have a different API end point for each data type, I used
query parameters in the API. Once the data is validated according to its type , we first commit it the DB. Here I am using
Mongo DB. I have used Pydantic to define the data models for both the raw data and the normalized data. Once the raw data
is stored in the DB, I use Claude to normalize the data by sending the raw data and the normalized schema. Normalizing with
Claude can be error-prone, and we may not get any meaningful result. In order to mitigate this I am running claude in a
Feedback loop where if I get validation errors from the previous call then I will incorporate that feedback in the subsequent
API call to Claude so that it refines it. Once we get the refined data, I then commit it to a different collection in DB
* All the GET API calls are served via a direct query on the DB. In order to have fast queries I have created indices on
the fields that we want to query ``apps, devices, users & ci_id``. If the value is present in the DB then all the matching
records are fetched otherwise we return null.
* For the ``POST /ask`` API I have used the official Mongo DB MCP server along with claude to interact with the DB and
fetch results for the queries. When the user makes a POST request we call claude which will connect to the MCP server that
has all the appropriate tools. Claude then uses these tools to fetch information asked int the query

### Limitations & Improvements
Because of the time constraint I could not implement the below things which will be an absolute must in production setting
* Robust error and exception handling
* Local DB cache to have superfast reads
* Fallback to handle normalization when Claude model fails
* If I had more time I would have written unit tests

### What doesn't work
 * Anthropic 429 throttling: The service will auto retry and generate response after the wait time.

### AI Usage
I have used Claude Sonnet 4 from Anthropic to do the following
* Normalize the raw logs data
* Use Calude with tools to search the DB using natural language queries

### API Usage Examples
``POST /ingest``
```
Ingesting hardware data

curl -X POST "http://localhost:8000/ingest?data_type=hardware" -H "Content-Type: application/json" -d '[{"device_id":"C-19283","hostname":"laptop-jdoe","assigned_to":"John D.","os":"macos","ip_address":"10.10.22.5","last_checkin":"2024-06-12T14:30:00Z","location":"New York HQ","encryption_status":"FileVault Enabled","status":"active"}, {"device_id":"C-87412","hostname":"laptop-mlee","assigned_to":"Michelle Lee","os":"Windows 10 Pro","ip_address":"10.10.22.11","last_checkin":"2024-07-10T11:05:00Z","location":"London Office","encryption_status":"BitLocker Enabled","status":"active"}]'

Response: "Successfully inserted raw data [{'device_id': 'C-19283', 'hostname': 'laptop-jdoe', 'assigned_to': 'John D.', 'os': 'macos', 'ip_address': '10.10.22.5', 'last_checkin': '2024-06-12T14:30:00Z', 'location': 'New York HQ', 'encryption_status': 'FileVault Enabled', 'status': 'active'}, {'device_id': 'C-87412', 'hostname': 'laptop-mlee', 'assigned_to': 'Michelle Lee', 'os': 'Windows 10 Pro', 'ip_address': '10.10.22.11', 'last_checkin': '2024-07-10T11:05:00Z', 'location': 'London Office', 'encryption_status': 'BitLocker Enabled', 'status': 'active'}] with its normalized version [{'ci_type': 'device', 'ci_id': 'C-19283', 'hostname': 'laptop-jdoe', 'ip_address': '10.10.22.5', 'os': 'macOS', 'assigned_user': 'John D.', 'location': 'New York HQ', 'encryption': True, 'status': 'active', '_id': ObjectId('68f507c42a8f69a652338503')}]"

Ingesting Okta data

curl -X POST "http://localhost:8000/ingest?data_type=okta" -H "Content-Type: application/json" -d '[{"user_id":"u_110","name":"Jane Doe","email":"jane.d@example.com","groups":["Engineering","Admins"],"apps":["GitHub","Slack","Salesforce"],"mfa_enabled":true,"last_login":"2024-07-15T10:03:00Z","status":"ACTIVE"}, {"user_id":"u_235","name":"Carlos S.","email":"c.santos@example.com","groups":["HR"],"apps":["Workday"],"mfa_enabled":false,"last_login":"2024-06-21T08:41:00Z","status":"ACTIVE"}]'

Response : "Successfully inserted raw data [{'user_id': 'u_110', 'name': 'Jane Doe', 'email': 'jane.d@example.com', 'groups': ['Engineering', 'Admins'], 'apps': ['GitHub', 'Slack', 'Salesforce'], 'mfa_enabled': True, 'last_login': '2024-07-15T10:03:00Z', 'status': 'ACTIVE'}, {'user_id': 'u_235', 'name': 'Carlos S.', 'email': 'c.santos@example.com', 'groups': ['HR'], 'apps': ['Workday'], 'mfa_enabled': False, 'last_login': '2024-06-21T08:41:00Z', 'status': 'ACTIVE'}] with its normalized version [{'ci_type': 'user', 'ci_id': 'u_110', 'name': 'Jane Doe', 'email': 'jane.d@example.com', 'apps': ['GitHub', 'Slack', 'Salesforce'], 'mfa_enabled': True, 'last_login': '2024-07-15T10:03:00Z', 'status': 'active', '_id': ObjectId('68f507862a8f69a652338501')}]
```

``GET /devices``
```
curl -X GET "http://localhost:8000/devices"         
["C-19283","C-87412"]                                        
```

``GET /users``
```
 curl -X GET "http://localhost:8000/users"  
["u_110","u_235"]                                              
```

``GET /apps``
```
STLLabsProject %  curl -X GET "http://localhost:8000/apps"
["GitHub","Salesforce","Slack","Workday"]     
```

``POST /ask``

```
 curl -X POST "http://localhost:8000/ask" -H "Content-Type: application/json" -d '"what all are the apps used by users"'

"{\n    \"answer\": \"## Summary\\n\\nI have successfully connected to the MongoDB instance at `mongodb://localhost:27017/stllabs` and analyzed the data to find information about apps used by users.\\n\\n### Apps Used by Users\\n\\nBased on the analysis of both the `logs` and `normalized_logs` collections, here are **all the apps used by users**:\\n\\n1. **GitHub**\\n2. **Salesforce** \\n3. **Slack**\\n\\n### Key Findings:\\n- There are **3 unique applications** being used across the organization\\n- Both collections (`logs` and `normalized_logs`) contain the same set of applications\\n- Each application appears to have at least 1 unique user associated with it\\n- The applications represent common business tools:\\n  - **GitHub**: Development/code repository platform\\n  - **Salesforce**: CRM and customer management platform  \\n  - **Slack**: Team communication and collaboration platform\\n\\nThis gives you a complete overview of the application landscape that users are accessing in your stllabs environment.\",\n    \"iterations\": 8\n}"

```

```
 curl -X POST "http://localhost:8000/ask" -H "Content-Type: application/json" -d '"which users dont have MFA"'
 
 "{\n    \"answer\": \"Based on my analysis of your MongoDB database at `mongodb://localhost:27017/stllabs`, here's what I found regarding users who don't have MFA enabled:\\n\\n## Results Summary\\n\\n**Users without MFA (or with missing MFA information):**\\n\\n### From `normalized_logs` collection:\\n- **1 user** identified: **John D.** (assigned_user field)\\n  - This user has no `mfa_enabled` field present (missing MFA configuration)\\n  - No name or email information available in this record\\n\\n### From `logs` collection:\\n- **1 user record** with missing MFA information\\n  - This record has completely empty user fields but lacks MFA configuration\\n\\n### Users with MFA enabled:\\n- **Jane Doe** (jane.d@example.com, user_id: u_110) - has MFA enabled across multiple log entries\\n\\n## Key Findings:\\n1. **Most users have MFA enabled** - The majority of user records show `mfa_enabled: true`\\n2. **John D.** appears to be the primary user without MFA setup\\n3. **One unidentified user record** exists without any MFA configuration in the logs collection\\n\\n## Recommendation:\\nYou should ensure that **John D.** gets MFA configured, and investigate the incomplete user record in the logs collection to determine if it represents an actual user account that needs MFA setup.\\n\\nWould you like me to provide more detailed information about these users or help you investigate further?\",\n    \"iterations\": 12\n}"
```

```
curl -X POST "http://localhost:8000/ask" -H "Content-Type: application/json" -d '"what cities are present in the data"'

"{\n    \"answer\": \"Based on my analysis of the stllabs database, here are the cities/locations present in the data:\\n\\n## Cities Found in the Data:\\n\\n1. **New York HQ** - This appears to be the main location with data entries\\n2. **null/unspecified locations** - Some records don't have location information specified\\n\\nBoth the \\\"normalized_logs\\\" and \\\"logs\\\" collections contain the same location values. The primary city represented in your data is **New York HQ**, which suggests this might be the headquarters or main office location for the organization. Some records have missing location data (null values), which might indicate either remote work, unassigned devices, or incomplete data entry.\\n\\nWould you like me to provide more details about the records in each location, such as how many entries are associated with each city?\",\n    \"iterations\": 6\n}"
```
