import sys
from datetime import datetime

import blpapi

SESSION_STARTED         = blpapi.Name("SessionStarted")
SESSION_STARTUP_FAILURE = blpapi.Name("SessionStartupFailure")
SERVICE_OPENED          = blpapi.Name("ServiceOpened")
SERVICE_OPEN_FAILURE    = blpapi.Name("ServiceOpenFailure")
ERROR_INFO              = blpapi.Name("ErrorInfo")
CREATE_ORDER            = blpapi.Name("CreateOrder")
SUBSCRIPTION_FAILURE            = blpapi.Name("SubscriptionFailure")
SUBSCRIPTION_STARTED            = blpapi.Name("SubscriptionStarted")
SUBSCRIPTION_TERMINATED         = blpapi.Name("SubscriptionTerminated")
ORDER_ROUTE_FIELDS              = blpapi.Name("OrderRouteFields")

d_service = "//blp/emapisvc"
d_service_data = "//blp/refdata"
d_host = "localhost"
d_port = 8194
orderSubscriptionID = blpapi.CorrelationId(98)


class SessionEventHandler:

    def __init__(self, order_map, strategy_list):
        self.live_order_map = order_map
        self.strategy_list = strategy_list
        self.emsx_service_is_opened = False
        self.data_service_is_opened = False

    def processEvent(self, event, session):
        try:
            if event.eventType() == blpapi.Event.SESSION_STATUS:
                self.processSessionStatusEvent(event, session)

            elif event.eventType() == blpapi.Event.SERVICE_STATUS:
                self.processServiceStatusEvent(event, session)

            elif event.eventType() == blpapi.Event.RESPONSE:
                self.processResponseEvent(event)
            elif event.eventType() == blpapi.Event.SUBSCRIPTION_STATUS:
                self.processSubscriptionStatusEvent(event, session)

            elif event.eventType() == blpapi.Event.SUBSCRIPTION_DATA:
                self.processSubscriptionDataEvent(event)

            else:
                self.processMiscEvents(event)

        except:
            print("Exception:  %s" % sys.exc_info()[0])

        return

    def processSessionStatusEvent(self, event, session):
        print("Processing SESSION_STATUS event")

        for msg in event:
            if msg.messageType() == SESSION_STARTED:
                print("Session started...")
                session.openServiceAsync(d_service)
                session.openServiceAsync(d_service_data)

            elif msg.messageType() == SESSION_STARTUP_FAILURE:
                print("Error: Session startup failed")

            else:
                print(msg)

    def processServiceStatusEvent(self, event, session):
        print("Processing SERVICE_STATUS event")

        for msg in event:

            if msg.messageType() == SERVICE_OPENED:
                print(f"{msg.getElementAsString('serviceName')} service opened...")
                if msg.getElementAsString('serviceName') == d_service:
                    self.emsx_service_is_opened = True
                if msg.getElementAsString('serviceName') == d_service_data:
                    self.data_service_is_opened = True

            elif msg.messageType() == SERVICE_OPEN_FAILURE:
                print("Error: Service failed to open")

    def processResponseEvent(self, event):
        print("Processing RESPONSE event")

        for msg in event:

            print("MESSAGE: %s" % msg.toString())
            print("CORRELATION ID: %d" % msg.correlationIds()[0].value())
            print("MESSAGE TYPE: %s" % msg.messageType())

            if msg.messageType() == ERROR_INFO:
                errorCode = msg.getElementAsInteger("ERROR_CODE")
                errorMessage = msg.getElementAsString("ERROR_MESSAGE")
                print("ERROR CODE: %d\tERROR MESSAGE: %s" % (errorCode, errorMessage))
            elif msg.messageType() == CREATE_ORDER:
                emsx_sequence = msg.getElementAsInteger("EMSX_SEQUENCE")
                message = msg.getElementAsString("MESSAGE")
                print("EMSX_SEQUENCE: %d\tMESSAGE: %s" % (emsx_sequence, message))

    def processSubscriptionStatusEvent(self, event, session):
        print("Processing SUBSCRIPTION_STATUS event")

        for msg in event:

            if msg.messageType() == SUBSCRIPTION_STARTED:

                if msg.correlationIds()[0].value() == orderSubscriptionID.value():
                    print("Order subscription started successfully")

            elif msg.messageType() == SUBSCRIPTION_FAILURE:
                print("Error: Subscription failed", file=sys.stderr)
                print("MESSAGE: %s" % (msg), file=sys.stderr)

                reason = msg.getElement("reason");
                errorcode = reason.getElementAsInteger("errorCode")
                description = reason.getElementAsString("description")

                print("Error: (%d) %s" % (errorcode, description), file=sys.stderr)

            elif msg.messageType() == SUBSCRIPTION_TERMINATED:
                print("Error: Subscription terminated", file=sys.stderr)
                print("MESSAGE: %s" % (msg), file=sys.stderr)


    def processMiscEvents(self, event):

        print("Processing " + event.eventType() + " event")

        for msg in event:
            print("MESSAGE: %s" % (msg.tostring()))

    def processSubscriptionDataEvent(self, event):
        # print ("Processing SUBSCRIPTION_DATA event")

        for msg in event:

            if msg.messageType() == ORDER_ROUTE_FIELDS:

                event_status = msg.getElementAsInteger("EVENT_STATUS")

                if event_status == 1:

                    if msg.correlationIds()[0].value() == orderSubscriptionID.value():
                        # print ("O", end=".",)
                        print(self.live_order_map),
                        pass

                elif event_status == 11:

                    if msg.correlationIds()[0].value() == orderSubscriptionID.value():
                        print("Order - End of initial paint")

                else:
                    print("")

                    if msg.correlationIds()[0].value() == orderSubscriptionID.value():
                        api_seq_num = msg.getElementAsInteger("API_SEQ_NUM") if msg.hasElement("API_SEQ_NUM") else 0
                        emsx_account = msg.getElementAsString("EMSX_ACCOUNT") if msg.hasElement("EMSX_ACCOUNT") else ""
                        emsx_amount = msg.getElementAsInteger("EMSX_AMOUNT") if msg.hasElement("EMSX_AMOUNT") else 0
                        emsx_arrival_price = msg.getElementAsFloat("EMSX_ARRIVAL_PRICE") if msg.hasElement("EMSX_ARRIVAL_PRICE") else 0
                        emsx_asset_class = msg.getElementAsString("EMSX_ASSET_CLASS") if msg.hasElement("EMSX_ASSET_CLASS") else ""
                        msg.getElementAsString("EMSX_ASSIGNED_TRADER") if msg.hasElement("EMSX_ASSIGNED_TRADER") else ""
                        emsx_avg_price = msg.getElementAsFloat("EMSX_AVG_PRICE") if msg.hasElement("EMSX_AVG_PRICE") else 0
                        msg.getElementAsString("EMSX_BASKET_NAME") if msg.hasElement("EMSX_BASKET_NAME") else ""
                        msg.getElementAsInteger("EMSX_BASKET_NUM") if msg.hasElement("EMSX_BASKET_NUM") else 0
                        msg.getElementAsString("EMSX_BLOCK_ID") if msg.hasElement("EMSX_BLOCK_ID") else ""
                        msg.getElementAsString("EMSX_BROKER") if msg.hasElement("EMSX_BROKER") else ""
                        msg.getElementAsFloat("EMSX_BSE_AVG_PRICE") if msg.hasElement("EMSX_BSE_AVG_PRICE") else 0
                        emsx_cfd_flag = msg.getElementAsString("EMSX_CFD_FLAG") if msg.hasElement("EMSX_CFD_FLAG") else ""
                        msg.getElementAsFloat("EMSX_COMM_RATE") if msg.hasElement("EMSX_COMM_RATE") else 0
                        msg.getElementAsString("EMSX_CURRENCY_PAIR") if msg.hasElement("EMSX_CURRENCY_PAIR") else ""
                        emsx_custom_note1 = msg.getElementAsString("EMSX_CUSTOM_NOTE1") if msg.hasElement("EMSX_CUSTOM_NOTE1") else ""
                        emsx_custom_note2 = msg.getElementAsString("EMSX_CUSTOM_NOTE2") if msg.hasElement("EMSX_CUSTOM_NOTE2") else ""
                        emsx_custom_note3 = msg.getElementAsString("EMSX_CUSTOM_NOTE3") if msg.hasElement("EMSX_CUSTOM_NOTE3") else ""
                        emsx_custom_note4 = msg.getElementAsString("EMSX_CUSTOM_NOTE4") if msg.hasElement("EMSX_CUSTOM_NOTE4") else ""
                        emsx_custom_note5 = msg.getElementAsString("EMSX_CUSTOM_NOTE5") if msg.hasElement("EMSX_CUSTOM_NOTE5") else ""
                        emsx_date = msg.getElementAsInteger("EMSX_DATE") if msg.hasElement("EMSX_DATE") else 0
                        emsx_exchange = msg.getElementAsString("EMSX_EXCHANGE") if msg.hasElement("EMSX_EXCHANGE") else ""
                        emsx_exec_instruction = msg.getElementAsString("EMSX_EXEC_INSTRUCTION") if msg.hasElement("EMSX_EXEC_INSTRUCTION") else ""
                        emsx_filled = msg.getElementAsInteger("EMSX_FILLED") if msg.hasElement("EMSX_FILLED") else 0
                        emsx_hand_instruction = msg.getElementAsString("EMSX_HAND_INSTRUCTION") if msg.hasElement("EMSX_HAND_INSTRUCTION") else ""
                        emsx_idle_amount = msg.getElementAsInteger("EMSX_IDLE_AMOUNT") if msg.hasElement("EMSX_IDLE_AMOUNT") else 0
                        emsx_investor_id = msg.getElementAsString("EMSX_INVESTOR_ID") if msg.hasElement("EMSX_INVESTOR_ID") else ""
                        emsx_isin = msg.getElementAsString("EMSX_ISIN") if msg.hasElement("EMSX_ISIN") else ""
                        emsx_limit_price = msg.getElementAsFloat("EMSX_LIMIT_PRICE") if msg.hasElement("EMSX_LIMIT_PRICE") else 0
                        emsx_notes = msg.getElementAsString("EMSX_NOTES") if msg.hasElement("EMSX_NOTES") else ""
                        emsx_order_as_of_date = msg.getElementAsInteger("EMSX_ORDER_AS_OF_DATE") if msg.hasElement("EMSX_ORDER_AS_OF_DATE") else 0
                        emsx_order_as_of_time_microsec = msg.getElementAsFloat("EMSX_ORDER_AS_OF_TIME_MICROSEC") if msg.hasElement("EMSX_ORDER_AS_OF_TIME_MICROSEC") else 0
                        emsx_order_type = msg.getElementAsString("EMSX_ORDER_TYPE") if msg.hasElement("EMSX_ORDER_TYPE") else ""
                        emsx_percent_remain = msg.getElementAsFloat("EMSX_PERCENT_REMAIN") if msg.hasElement("EMSX_PERCENT_REMAIN") else 0
                        emsx_pm_uuid = msg.getElementAsInteger("EMSX_PM_UUID") if msg.hasElement("EMSX_PM_UUID") else 0
                        emsx_principle = msg.getElementAsFloat("EMSX_PRINCIPAL") if msg.hasElement("EMSX_PRINCIPAL") else 0
                        emsx_product = msg.getElementAsString("EMSX_PRODUCT") if msg.hasElement("EMSX_PRODUCT") else ""
                        emsx_remain_balance = msg.getElementAsFloat("EMSX_REMAIN_BALANCE") if msg.hasElement("EMSX_REMAIN_BALANCE") else 0
                        emsx_sec_name = msg.getElementAsString("EMSX_SEC_NAME") if msg.hasElement("EMSX_SEC_NAME") else ""
                        emsx_sedol = msg.getElementAsString("EMSX_SEDOL") if msg.hasElement("EMSX_SEDOL") else ""
                        emsx_sequence = msg.getElementAsInteger("EMSX_SEQUENCE") if msg.hasElement("EMSX_SEQUENCE") else 0
                        msg.getElementAsInteger("EMSX_SETTLE_DATE") if msg.hasElement("EMSX_SETTLE_DATE") else 0
                        emsx_side = msg.getElementAsString("EMSX_SIDE") if msg.hasElement("EMSX_SIDE") else ""
                        emsx_start_amount = msg.getElementAsInteger("EMSX_START_AMOUNT") if msg.hasElement("EMSX_START_AMOUNT") else 0
                        emsx_status = msg.getElementAsString("EMSX_STATUS") if msg.hasElement("EMSX_STATUS") else ""
                        msg.getElementAsString("EMSX_STRATEGY_TYPE") if msg.hasElement("EMSX_STRATEGY_TYPE") else ""
                        emsx_ticker = msg.getElementAsString("EMSX_TICKER") if msg.hasElement("EMSX_TICKER") else ""
                        emsx_tif = msg.getElementAsString("EMSX_TIF") if msg.hasElement("EMSX_TIF") else ""
                        emsx_time_stamp = msg.getElementAsInteger("EMSX_TIME_STAMP") if msg.hasElement("EMSX_TIME_STAMP") else 0
                        emsx_time_stamp_microsec = msg.getElementAsFloat("EMSX_TIME_STAMP_MICROSEC") if msg.hasElement("EMSX_TIME_STAMP_MICROSEC") else 0
                        emsx_trad_uuid = msg.getElementAsInteger("EMSX_TRAD_UUID") if msg.hasElement("EMSX_TRAD_UUID") else 0
                        emsx_trader = msg.getElementAsString("EMSX_TRADER") if msg.hasElement("EMSX_TRADER") else ""
                        emsx_trader_notes = msg.getElementAsString("EMSX_TRADER_NOTES") if msg.hasElement("EMSX_TRADER_NOTES") else ""
                        emsx_type = msg.getElementAsString("EMSX_TYPE") if msg.hasElement("EMSX_TYPE") else ""
                        emsx_working = msg.getElementAsInteger("EMSX_WORKING") if msg.hasElement("EMSX_WORKING") else 0

                        # Do not save when order is out of scope
                        if emsx_custom_note4 not in self.strategy_list:
                            return

                        self.live_order_map[emsx_sequence] = {
                            "security_id": emsx_ticker,
                            "business_type": emsx_side,
                            "statue": emsx_status,
                            "quantity": emsx_amount,
                            "filled": emsx_filled,
                            "average_price": emsx_avg_price,
                            "strategy": emsx_custom_note4
                        }

            else:
                print("Error: Unexpected message", file=sys.stderr)


class SodDataProvider:
    # Same as update_sod_hedge_position
    def __init__(self, strategy_list):
        self.strategy_list = strategy_list
        pass

    def get_sod_of(trade_date):
        # sql get sod position by strategy
        pass


class BbgHedging(object):

    def __init__(self, strategy_list):
        self.live_order_map = {}
        # Use to filter sub data
        self.strategy_list = strategy_list
        session_options = blpapi.SessionOptions()
        session_options.setServerHost(d_host)
        session_options.setServerPort(d_port)
        print("Connecting to %s:%d" % (d_host, d_port))
        self.event_handler = SessionEventHandler(self.live_order_map, strategy_list)
        self.session = blpapi.Session(session_options, self.event_handler.processEvent)
        if not self.session.startAsync():
            print("Failed to start session.")
            return

    # Set limit = None for mkt orders
    # Currently dma order only, tell me if algo is needed
    def place_order(self, ticker, quantity, side, limit, strategy):
        service = self.session.getService(d_service)

        request = service.createRequest("CreateOrder")

        # The fields below are mandatory
        request.set("EMSX_TICKER", ticker)
        request.set("EMSX_AMOUNT", quantity)
        if limit is not None:
            request.set("EMSX_ORDER_TYPE", "LMT")
            request.set("EMSX_LIMIT_PRICE", limit)
        else:
            request.set("EMSX_ORDER_TYPE", "MKT")
        request.set("EMSX_TIF", "DAY")
        request.set("EMSX_HAND_INSTRUCTION", "ANY")
        request.set("EMSX_SIDE", side)
        # Optionals
        request.set("EMSX_CUSTOM_NOTE1", "LT@OneOrder")
        request.set("EMSX_CUSTOM_NOTE4", strategy)
        print("Request: %s" % request.toString())

        request_id = blpapi.CorrelationId()

        # Send request with eventQueue
        event_queue = blpapi.EventQueue()
        self.session.sendRequest(request, correlationId=request_id, eventQueue=event_queue)
        print(f"Order submitted for {ticker}")

        # Process eventQueue for response
        event = event_queue.nextEvent(timeout=1000)  # 1-second timeout in milliseconds
        if event.eventType() == blpapi.Event.RESPONSE:
            for msg in event:
                if msg.messageType() == "CreateOrder":
                    if msg.hasElement("EMSX_SEQUENCE"):
                        sequence = msg.getElementAsInteger("EMSX_SEQUENCE")
                        print(f"Order created: EMSX_SEQUENCE = {sequence} for {ticker}")
                        return sequence
                    else:
                        error = msg.getElementAsString("MESSAGE")
                        print(f"{datetime.now()}: Order failed for {ticker}: {error}")
                        raise ValueError(f"Order creation failed: {error}")
        elif event.eventType() == blpapi.Event.TIMEOUT:
            print(f"{datetime.now()}: Timeout waiting for order response for {ticker}")
            raise TimeoutError(f"Timeout waiting for order response for {ticker}")

    # 包含book_id下所有交易
    """    
    order_map:
    {"id_1": {“security_id": "NVDA US Equity", business_type: "BUY|SELL|SHRT|COVR", "status": "working", "quantity": 20, "filled": 10, "average_price": 5.5}
     "id_2": {...}
        ...
    }
    """

    # CLET only
    def place_order_and_route(self, ticker, quantity, side, limit):
        service = self.session.getService(d_service)
        request = service.createRequest("CreateOrderAndRouteEx")

        request.set("EMSX_TICKER", ticker)
        request.set("EMSX_AMOUNT", quantity)
        if limit is not None:
            request.set("EMSX_ORDER_TYPE", "LMT")
            request.set("EMSX_LIMIT_PRICE", limit)
        else:
            request.set("EMSX_ORDER_TYPE", "MKT")
        request.set("EMSX_TIF", "DAY")
        request.set("EMSX_HAND_INSTRUCTION", "DOT")
        request.set("EMSX_SIDE", side)
        request.set("EMSX_BROKER", "CLET")

        strategy = request.getElement("EMSX_STRATEGY_PARAMS")
        strategy.setElement("EMSX_STRATEGY_NAME", "DMA")

        indicator = strategy.getElement("EMSX_STRATEGY_FIELD_INDICATORS")
        data = strategy.getElement("EMSX_STRATEGY_FIELDS")

        # Strategy parameters must be appended in the correct order. See the output
        # of GetBrokerStrategyInfo request for the order. The indicator value is 0 for
        # a field that carries a value, and 1 where the field should be ignored

        print("Request: %s" % request.toString())

        self.requestID = blpapi.CorrelationId()
        event_queue = blpapi.EventQueue()
        self.session.sendRequest(request, correlationId=self.requestID, eventQueue=event_queue)
        print(f"Order submitted for {ticker}")

        # Process eventQueue for response
        event = event_queue.nextEvent(timeout=1000)  # 1-second timeout in milliseconds
        if event.eventType() == blpapi.Event.RESPONSE:
            for msg in event:
                if msg.messageType() == ERROR_INFO:
                    errorCode = msg.getElementAsInteger("ERROR_CODE")
                    errorMessage = msg.getElementAsString("ERROR_MESSAGE")
                    print ("ERROR CODE: %d\tERROR MESSAGE: %s" % (errorCode,errorMessage))
                elif msg.messageType() == "CreateOrderAndRouteEx":
                    emsx_sequence = msg.getElementAsInteger("EMSX_SEQUENCE")
                    emsx_route_id = msg.getElementAsInteger("EMSX_ROUTE_ID")
                    message = msg.getElementAsString("MESSAGE")
                    print ("EMSX_SEQUENCE: %d\tEMSX_ROUTE_ID: %d\tMESSAGE: %s" % (emsx_sequence,emsx_route_id,message))
        elif event.eventType() == blpapi.Event.TIMEOUT:
            print(f"{datetime.now()}: Timeout waiting for order response for {ticker}")
            raise TimeoutError(f"Timeout waiting for order response for {ticker}")

    # Call this to sub orders so that live_order_map is fed with stream data
    def subscribe_orders(self):
        print("Create Order Subscription")

        # orderTopic = d_service + "/order;team=TKTEAM?fields="
        orderTopic = d_service + "/order?fields="
        orderTopic = orderTopic + "API_SEQ_NUM,"
        orderTopic = orderTopic + "EMSX_ACCOUNT,"
        orderTopic = orderTopic + "EMSX_AMOUNT,"
        orderTopic = orderTopic + "EMSX_ARRIVAL_PRICE,"
        orderTopic = orderTopic + "EMSX_ASSET_CLASS,"
        orderTopic = orderTopic + "EMSX_ASSIGNED_TRADER,"
        orderTopic = orderTopic + "EMSX_AVG_PRICE,"
        orderTopic = orderTopic + "EMSX_BASKET_NAME,"
        orderTopic = orderTopic + "EMSX_BASKET_NUM,"
        orderTopic = orderTopic + "EMSX_BLOCK_ID,"
        orderTopic = orderTopic + "EMSX_BROKER,"
        orderTopic = orderTopic + "EMSX_BROKER_COMM,"
        orderTopic = orderTopic + "EMSX_BSE_AVG_PRICE,"
        orderTopic = orderTopic + "EMSX_BSE_FILLED,"
        orderTopic = orderTopic + "EMSX_BUYSIDE_LEI,"
        orderTopic = orderTopic + "EMSX_CFD_FLAG,"
        orderTopic = orderTopic + "EMSX_CLIENT_IDENTIFICATION,"
        orderTopic = orderTopic + "EMSX_COMM_DIFF_FLAG,"
        orderTopic = orderTopic + "EMSX_COMM_RATE,"
        orderTopic = orderTopic + "EMSX_CUSTOM_NOTE1,"
        orderTopic = orderTopic + "EMSX_CUSTOM_NOTE2,"
        orderTopic = orderTopic + "EMSX_CUSTOM_NOTE3,"
        orderTopic = orderTopic + "EMSX_CUSTOM_NOTE4,"
        orderTopic = orderTopic + "EMSX_CUSTOM_NOTE5,"
        orderTopic = orderTopic + "EMSX_CURRENCY_PAIR,"
        orderTopic = orderTopic + "EMSX_DATE,"
        orderTopic = orderTopic + "EMSX_DAY_AVG_PRICE,"
        orderTopic = orderTopic + "EMSX_DAY_FILL,"
        orderTopic = orderTopic + "EMSX_DIR_BROKER_FLAG,"
        orderTopic = orderTopic + "EMSX_EXCHANGE,"
        orderTopic = orderTopic + "EMSX_EXCHANGE_DESTINATION,"
        orderTopic = orderTopic + "EMSX_EXEC_INSTRUCTION,"
        orderTopic = orderTopic + "EMSX_FILL_ID,"
        orderTopic = orderTopic + "EMSX_FILLED,"
        orderTopic = orderTopic + "EMSX_GPI,"
        orderTopic = orderTopic + "EMSX_GTD_DATE,"
        orderTopic = orderTopic + "EMSX_HAND_INSTRUCTION,"
        orderTopic = orderTopic + "EMSX_IDLE_AMOUNT,"
        orderTopic = orderTopic + "EMSX_INVESTOR_ID,"
        orderTopic = orderTopic + "EMSX_ISIN,"
        orderTopic = orderTopic + "EMSX_LIMIT_PRICE,"
        orderTopic = orderTopic + "EMSX_MIFID_II_INSTRUCTION,"
        orderTopic = orderTopic + "EMSX_MOD_PEND_STATUS,"
        orderTopic = orderTopic + "EMSX_NOTES,"
        orderTopic = orderTopic + "EMSX_NSE_AVG_PRICE,"
        orderTopic = orderTopic + "EMSX_NSE_FILLED,"
        orderTopic = orderTopic + "EMSX_ORD_REF_ID,"
        orderTopic = orderTopic + "EMSX_ORDER_AS_OF_DATE,"
        orderTopic = orderTopic + "EMSX_ORDER_AS_OF_TIME_MICROSEC,"
        orderTopic = orderTopic + "EMSX_ORDER_TYPE,"
        orderTopic = orderTopic + "EMSX_ORIGINATE_TRADER,"
        orderTopic = orderTopic + "EMSX_ORIGINATE_TRADER_FIRM,"
        orderTopic = orderTopic + "EMSX_PERCENT_REMAIN,"
        orderTopic = orderTopic + "EMSX_PM_UUID,"
        orderTopic = orderTopic + "EMSX_PORT_MGR,"
        orderTopic = orderTopic + "EMSX_PORT_NAME,"
        orderTopic = orderTopic + "EMSX_PORT_NUM,"
        orderTopic = orderTopic + "EMSX_POSITION,"
        orderTopic = orderTopic + "EMSX_PRINCIPAL,"
        orderTopic = orderTopic + "EMSX_PRODUCT,"
        orderTopic = orderTopic + "EMSX_QUEUED_DATE,"
        orderTopic = orderTopic + "EMSX_QUEUED_TIME,"
        orderTopic = orderTopic + "EMSX_QUEUED_TIME_MICROSEC,"
        orderTopic = orderTopic + "EMSX_REASON_CODE,"
        orderTopic = orderTopic + "EMSX_REASON_DESC,"
        orderTopic = orderTopic + "EMSX_REMAIN_BALANCE,"
        orderTopic = orderTopic + "EMSX_ROUTE_ID,"
        orderTopic = orderTopic + "EMSX_ROUTE_PRICE,"
        orderTopic = orderTopic + "EMSX_SEC_NAME,"
        orderTopic = orderTopic + "EMSX_SEDOL,"
        orderTopic = orderTopic + "EMSX_SEQUENCE,"
        orderTopic = orderTopic + "EMSX_SETTLE_AMOUNT,"
        orderTopic = orderTopic + "EMSX_SETTLE_DATE,"
        orderTopic = orderTopic + "EMSX_SI,"
        orderTopic = orderTopic + "EMSX_SIDE,"
        orderTopic = orderTopic + "EMSX_START_AMOUNT,"
        orderTopic = orderTopic + "EMSX_STATUS,"
        orderTopic = orderTopic + "EMSX_STEP_OUT_BROKER,"
        orderTopic = orderTopic + "EMSX_STOP_PRICE,"
        orderTopic = orderTopic + "EMSX_STRATEGY_END_TIME,"
        orderTopic = orderTopic + "EMSX_STRATEGY_PART_RATE1,"
        orderTopic = orderTopic + "EMSX_STRATEGY_PART_RATE2,"
        orderTopic = orderTopic + "EMSX_STRATEGY_START_TIME,"
        orderTopic = orderTopic + "EMSX_STRATEGY_STYLE,"
        orderTopic = orderTopic + "EMSX_STRATEGY_TYPE,"
        orderTopic = orderTopic + "EMSX_TICKER,"
        orderTopic = orderTopic + "EMSX_TIF,"
        orderTopic = orderTopic + "EMSX_TIME_STAMP,"
        orderTopic = orderTopic + "EMSX_TIME_STAMP_MICROSEC,"
        orderTopic = orderTopic + "EMSX_TRAD_UUID,"
        orderTopic = orderTopic + "EMSX_TRADE_DESK,"
        orderTopic = orderTopic + "EMSX_TRADER,"
        orderTopic = orderTopic + "EMSX_TRADER_NOTES,"
        orderTopic = orderTopic + "EMSX_TS_ORDNUM,"
        orderTopic = orderTopic + "EMSX_TYPE,"
        orderTopic = orderTopic + "EMSX_UNDERLYING_TICKER,"
        orderTopic = orderTopic + "EMSX_USER_COMM_AMOUNT,"
        orderTopic = orderTopic + "EMSX_USER_COMM_RATE,"
        orderTopic = orderTopic + "EMSX_USER_FEES,"
        orderTopic = orderTopic + "EMSX_USER_NET_MONEY,"
        orderTopic = orderTopic + "EMSX_WORK_PRICE,"
        orderTopic = orderTopic + "EMSX_WORKING,"
        orderTopic = orderTopic + "EMSX_YELLOW_KEY"

        subscriptions = blpapi.SubscriptionList()

        subscriptions.add(topic=orderTopic, correlationId=orderSubscriptionID)

        self.session.subscribe(subscriptions)

    def get_order_map(self):
        # 未来从sql lite里extract order_map
        return self.live_order_map

    # The function does not guarantee a successful cancellation, must confirm the order status in live_order_map after calling this method
    def send_cancel_request(self, order_id: str):
        service = self.session.getService(d_service)
        print("Service opened...")

        request = service.createRequest("CancelOrderEx")

        request.getElement("EMSX_SEQUENCE").appendValue(order_id)

        print("Request: %s" % request.toString())

        request_id = blpapi.CorrelationId()

        self.session.sendRequest(request, correlationId=request_id)


    def request_last_price(self, ticker="700 HK Equity"):
        """Request the last price (PX_LAST) for a ticker."""

        mktdata_service = self.session.getService("//blp/refdata")
        request = mktdata_service.createRequest("ReferenceDataRequest")
        request.getElement("securities").appendValue(ticker)
        request.getElement("fields").appendValue("PX_LAST")

        correlation_id = blpapi.CorrelationId(ticker)
        event_queue = blpapi.EventQueue()  # Dedicated queue for this request
        self.session.sendRequest(request, correlationId=correlation_id, eventQueue=event_queue)
        print(f"Price request submitted for {ticker}")

        event = event_queue.nextEvent(timeout=400)  # 300ms will cause timeout
        if event.eventType() == blpapi.Event.RESPONSE:
            for msg in event:
                if msg.messageType() == "ReferenceDataResponse":
                    securities = msg.getElement("securityData")
                    for sec in securities.values():
                        if sec.hasElement("fieldData"):
                            field_data = sec.getElement("fieldData")
                            if field_data.hasElement("PX_LAST"):
                                price = field_data.getElementAsFloat("PX_LAST")
                                print(f"Last price for {ticker}: {price}")
                                return price
                            else:
                                print(f"{datetime.now()}: No PX_LAST for {ticker}")
                                raise ValueError(f"No PX_LAST data for {ticker}")
                        else:
                            print(f"{datetime.now()}: Invalid ticker {ticker}")
                            raise ValueError(f"Invalid ticker {ticker}")
        elif event.eventType() == blpapi.Event.TIMEOUT:
            print(f"{datetime.now()}: Timeout waiting for price response for {ticker}")
            raise TimeoutError(f"Timeout waiting for price response for {ticker}")

    def batch_request_bdp(self, tickers, retries=3):

        refdata_service = self.session.getService("//blp/refdata")
        request = refdata_service.createRequest("ReferenceDataRequest")
        for ticker in tickers:
            request.getElement("securities").appendValue(ticker)
        request.getElement("fields").appendValue("FUT_CONT_SIZE")
        request.getElement("fields").appendValue("CRNCY")
        request.getElement("fields").appendValue("ID_MIC_PRIM_EXCH")

        results = []
        for attempt in range(retries):
            correlation_id = blpapi.CorrelationId(f"batch_bdp_{attempt}")
            event_queue = blpapi.EventQueue()
            self.session.sendRequest(request, correlationId=correlation_id, eventQueue=event_queue)
            print(f"Ref data request submitted (Attempt {attempt + 1}/{retries})")
            while True:
                event = event_queue.nextEvent(timeout=15000)
                if event.eventType() in [blpapi.Event.PARTIAL_RESPONSE, blpapi.Event.RESPONSE]:
                    for msg in event:
                        if msg.messageType() == "ReferenceDataResponse":
                            security_data = msg.getElement("securityData")
                            for security in security_data.values():
                                ticker = security.getElementAsString("security")
                                multiplier = None
                                currency = None
                                mic = None
                                if security.hasElement("fieldData"):
                                    field_data = security.getElement("fieldData")
                                    if field_data.hasElement("FUT_CONT_SIZE"):
                                        multiplier = field_data.getElementAsFloat("FUT_CONT_SIZE")
                                    else:
                                        multiplier = 1
                                    if field_data.hasElement("CRNCY"):
                                        currency = field_data.getElementAsString("CRNCY")
                                    else:
                                        print(f"{datetime.now()}: No CRNCY for {ticker}")
                                    if field_data.hasElement("ID_MIC_PRIM_EXCH"):
                                        mic = field_data.getElementAsString("ID_MIC_PRIM_EXCH")
                                    else:
                                        mic = None
                                results.append({"bbg_ticker": ticker, "multiplier": multiplier, "currency": currency, "mic": mic})

                if event.eventType() == blpapi.Event.RESPONSE:
                    print(f"Ref data acquired.")
                    return results

                elif event.eventType() == blpapi.Event.TIMEOUT:
                    print(f"{datetime.now()}: Timeout for batch request BDP, {'retrying' if attempt < retries - 1 else 'giving up'}")
                    if attempt == retries - 1:
                        raise TimeoutError(f"Timeout waiting for BDP response for batch request after {retries} attempts")


    def batch_request_bdh(self, tickers, date, retries=3):

        refdata_service = self.session.getService("//blp/refdata")
        request = refdata_service.createRequest("HistoricalDataRequest")
        for ticker in tickers:
            request.getElement("securities").appendValue(ticker)
        request.getElement("fields").appendValue("PX_LAST")
        request.set("periodicitySelection", "DAILY")

        # Default to today if date not provided
        if date is None:
            date = datetime.now().strftime("%Y%m%d")

        request.set("startDate", date)
        request.set("endDate", date)

        results = []
        for attempt in range(retries):
            correlation_id = blpapi.CorrelationId(f"batch_bdh_{attempt}")
            event_queue = blpapi.EventQueue()
            self.session.sendRequest(request, correlationId=correlation_id, eventQueue=event_queue)
            print(f"Historical data request submitted on {date} (Attempt {attempt + 1}/{retries})")
            while True:
                event = event_queue.nextEvent(timeout=15000)
                if event.eventType() in [blpapi.Event.PARTIAL_RESPONSE, blpapi.Event.RESPONSE]:
                    for msg in event:
                        if msg.messageType() == "HistoricalDataResponse":
                            security_data = msg.getElement("securityData")
                            ticker = security_data.getElementAsString("security")
                            field_data = security_data.getElement("fieldData")
                            price = None
                            status = "Success"
                            if field_data.numValues() > 0:
                                for data in field_data.values():
                                    if data.hasElement("PX_LAST"):
                                        price = data.getElementAsFloat("PX_LAST")
                                    else:
                                        status = "No PX_LAST data"

                            results.append({"bbg_ticker": ticker, "value_date": date, "close_price": price, "status": status})

                if event.eventType() == blpapi.Event.RESPONSE:
                    print(f"Historical data acquired on {date}.")
                    return results

                elif event.eventType() == blpapi.Event.TIMEOUT:
                    print(f"{datetime.now()}: Timeout for batch request BDH, {'retrying' if attempt < retries - 1 else 'giving up'}")
                    if attempt == retries - 1:
                        raise TimeoutError(f"Timeout waiting for BDH response for batch request on {date} after {retries} attempts")


if __name__ == '__main__':
    bbg = BbgHedging([""])
    # Wait bbg service to run, a bbg terminal is required to be logged on
    while not bbg.event_handler.emsx_service_is_opened or not bbg.event_handler.data_service_is_opened:
        pass
    # Call this to sub orders so that live_order_map is fed with stream data
    result = bbg.batch_request_bdh(['TSLA US EQUITY', 'XUK5 Index'], '20250428')
    #print(result)

    #result = bbg.batch_request_bdp(['TSLA US EQUITY', 'XUK5 Index'])
    #print(result)
    emasgd_spread = 0.008
    emasgd_mid = 1.197
    #bbg.place_order_and_route("EMASGD SP Equity", 50000, "BUY", emasgd_mid - emasgd_spread)
    #bbg.place_order_and_route("EMASGD SP Equity", 50000, "SELL", emasgd_mid + emasgd_spread)

    emausd_spread = 0.006
    emausd_mid = 0.919
    #bbg.place_order_and_route("EMAUSD SP Equity", 65000, "BUY", emausd_mid - emausd_spread)
    #bbg.place_order_and_route("EMAUSD SP Equity", 65000, "SELL", emausd_mid + emausd_spread)

    incsgd_spread = 0.003
    incsgd_mid = 0.969
    #bbg.place_order_and_route("INCSGD SP Equity", 75000, "BUY", incsgd_mid - incsgd_spread)
    #bbg.place_order_and_route("INCSGD SP Equity", 75000, "SELL", incsgd_mid + incsgd_spread)

    incnh_spread = 0.02
    incnh_mid = 5.35
    #bbg.place_order_and_route("ICHCNH SP Equity", 75000, "BUY", incnh_mid - incnh_spread)
    #bbg.place_order_and_route("ICHCNH SP Equity", 75000, "SELL", incnh_mid + incnh_spread)
    try:
        # Wait for enter key to exit application
        print("Press ENTER to quit")
        input()
    finally:
        bbg.session.stop()
