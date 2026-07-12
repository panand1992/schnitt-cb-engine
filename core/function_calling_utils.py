import requests
from loguru import logger

from pipecat.adapters.schemas.function_schema import FunctionSchema
from pipecat.processors.frameworks.rtvi import RTVIServerMessageFrame
from pipecat.services.llm_service import FunctionCallParams

product_details_function = FunctionSchema(
    name="get_product_details",
    description="""Retrieves detailed information about a specific product from Chhappan Bhog's catalog. 
    
    CALL THIS IMMEDIATELY when customer:
    - Mentions any product name (Kaju Katli, Gulab Jamun, Ladoo, etc.)
    - Asks about price, availability, or details of a product
    - Says phrases like: "dikhao", "batao", "kya hai", "kitne ka hai", "available hai kya"
    - Asks "ye kya hai" or "isme kya hai"
    
    Examples that should trigger this function:
    - "Kaju Katli kitne ki hai?" → get_product_details("Kaju Katli")
    - "Mewa Bites dikhao" → get_product_details("Mewa Bites")
    - "Gulab Jamun available hai?" → get_product_details("Gulab Jamun")
    - "Kalakand ke bare mein batao" → get_product_details("Kalakand")
    
    Do NOT ask for permission - just call this function when a product is mentioned.""",
    properties={
        "product_name": {
            "type": "string",
            "description": "The exact name of the product mentioned by the customer (e.g., 'Kaju Katli', 'Gulab Jamun', 'Mewa Bites')",
        },
    },
    required=["product_name"],
)

hamper_details_function = FunctionSchema(
    name="get_hamper_details",
    description="Retrieves detailed information about gift hampers, gift boxes, and combo packages from Chhappan Bhog's catalog. Call this function when customers ask about gifting options, hampers, boxes, combos, or packaged assortments.",
    properties={
        "hamper_name": {
            "type": "string",
            "description": "The name of the gift hamper or box (e.g., 'Premium Festival Hamper', 'Diwali Sweet Box', 'Assorted Mithai Box')",
        },
    },
    required=["hamper_name"],
)

checkout_function = FunctionSchema(
    name="process_checkout",
    description="""Processes checkout when customer wants to place order and complete purchase.
    
    CALL THIS when customer indicates purchase intent:
    - "Order karna hai", "order kar do", "confirm karo"
    - "Pack kar do", "bhej do", "delivery kar do"
    - "Checkout", "buy now", "place order"
    - "Ye sab le lunga", "bill banao", "payment karunga"
    - "Bas itna hi chahiye", "ho gaya", "aur nahi chahiye"
    - "Ghar bhej do", "parcel kar do"
    
    Do NOT call this for "cart mein daalo" - that's add_to_cart.
    Only call when customer wants to complete the purchase, not just add to cart.""",
    properties={},
    required=[],
)

add_to_cart_function = FunctionSchema(
    name="add_to_cart",
    description="""Adds items to the shopping cart. 
    
    CALL THIS when customer indicates they want to add something to cart:
    - "Cart mein daalo", "cart mein add karo", "ye add karo"
    - "Isko cart mein rakhna", "basket mein daalo", "ye rakh lo"
    - "Add to cart", "save this", "hold this"
    - "Baad mein lunga", "abhi cart mein daal do"
    
    SPECIAL HANDLING:
    - If customer says "ye add karo" or "isko add karo" WITHOUT specifying product name, leave item_name EMPTY (empty string "")
    - The system will automatically use the LAST product that was queried via get_product_details
    - Parse quantity from phrases: "do kilo" = 2, "500 gram" = 1, "ek packet" = 1
    - Parse weight from phrases: "do kilo" = "2kg", "500 gram" = "500g", "aadha kilo" = "500g"
    
    Examples:
    - "Ye add karo" (after showing Kaju Katli) → add_to_cart(item_name="", quantity=1, weight_variation="")
    - "Do kilo add kar do" → add_to_cart(item_name="", quantity=2, weight_variation="kg")
    - "Gulab Jamun 500 gram cart mein daalo" → add_to_cart(item_name="Gulab Jamun", quantity=1, weight_variation="500g")""",
    properties={
        "item_name": {
            "type": "string",
            "description": "Product name to add. Leave EMPTY (empty string) if customer says 'ye add karo' without specifying product - system will use last queried product automatically.",
            "default": ""
        },
        "quantity": {
            "type": "number",
            "description": "Quantity to add. Parse from: 'do' = 2, 'teen' = 3, 'ek' = 1, 'aadha' = 0.5. Default is 1.",
            "default": 1
        },
        "weight_variation": {
            "type": "string",
            "description": "Weight/size variation. Parse from: 'kilo' = 'kg', 'gram' = 'g', 'do kilo' = '2kg', '500 gram' = '500g', 'aadha kilo' = '500g'. Leave empty if not specified.",
            "default": ""
        }
    },
    required=[]
)


def fetch_product_details(product_name):
    try:
        data = {
            "messageType": "text",
            "messageText": f"Get product details of {product_name}"
        }
        response = requests.post(
            "https://image-engine.schnitt.ai/wa-api/send-voice-msg", 
            json=data,  # Use json parameter instead of data
            timeout=15  # Add timeout
        )
        
        if response.status_code == 200:
            result = response.json()
            logger.info(f"Product details fetched successfully for {product_name}")
            logger.debug(f"API Response: {result}")
            return result
        else:
            logger.error(f"Error fetching product details: Status {response.status_code}")
            return None
    except requests.exceptions.Timeout:
        logger.error(f"Timeout while fetching product details for {product_name}")
        return None
    except requests.exceptions.RequestException as e:
        logger.error(f"Request exception in fetch_product_details: {str(e)}")
        return None
    except Exception as e:
        logger.error(f"Unexpected exception in fetch_product_details: {str(e)}")
        return None

async def fetch_product_details_from_api(params: FunctionCallParams, rtvi_processor, last_product_state):
    try:
        args = params.arguments
        product_name = args.get("product_name", "")
        
        logger.debug(f"Fetching product details for: {product_name}")
        
        # Fetch product details
        api_resp = fetch_product_details(product_name)
        
        if api_resp:
            logger.debug(f"Product details retrieved : {api_resp}")
            product_id = None
            product_details = None
            for product in api_resp['botReplyJson']:
                if product.get("id"):
                    product_id = product["id"]
                    product_details = product
                    break
            last_product_state["last_product"] = product_details
            # Return the result in a clear format
            frame = RTVIServerMessageFrame(
                data={
                    "type": "redirect",
                    "payload": {
                        "productId": product_id
                    }
                }
            )
            await rtvi_processor.push_frame(frame)
            await params.result_callback(api_resp['botReply'])
        else:
            logger.error(f"Failed to fetch product details for {product_name}")
            await params.result_callback({
                "error": f"Could not retrieve details for {product_name}",
                "product_name": product_name
            })
    except Exception as e:
        logger.error(f"Error in fetch_product_details_from_api: {str(e)}")
        await params.result_callback({
            "error": f"Could not retrieve details for {product_name}",
            "product_name": product_name
        })


async def fetch_hamper_details_from_api(params: FunctionCallParams, rtvi_processor, last_product_state):
    try:
        args = params.arguments
        hamper_name = args.get("hamper_name", "")
        
        logger.debug(f"Fetching hamper details for: {hamper_name}")
        
        # Fetch hamper details
        api_resp = fetch_product_details(hamper_name)
        
        if api_resp:
            logger.debug(f"Hamper details retrieved: {api_resp}")
            product_id = None
            product_details = None
            for product in api_resp['botReplyJson']:
                if product.get("id"):
                    product_id = product["id"]
                    product_details = product
                    break
            last_product_state["last_product"] = product_details
            # Return the result in a clear format
            frame = RTVIServerMessageFrame(
                data={
                    "type": "redirect",
                    "payload": {
                        "productId": product_id
                    }
                }
            )
            await rtvi_processor.push_frame(frame)
            # Return the result in a clear format
            await params.result_callback(api_resp['botReply'])
        else:
            logger.error(f"Failed to fetch hamper details for {hamper_name}")
            await params.result_callback({
                "error": f"Could not retrieve details for {hamper_name}",
                "hamper_name": hamper_name
            })
    except Exception as e:
        logger.error(f"Error in fetch_hamper_details_from_api: {str(e)}")
        await params.result_callback({
            "error": f"Could not retrieve details for {hamper_name}",
            "hamper_name": hamper_name
        })

async def process_checkout_from_api(params: FunctionCallParams, rtvi_processor):
    frame = RTVIServerMessageFrame(
        data={
            "type": "checkout",
            "payload": []
        }
    )
    await rtvi_processor.push_frame(frame)


async def add_to_cart_from_api(params: FunctionCallParams, rtvi_processor, last_product_state):
    """Add items to cart, using the last queried product if not specified"""
    try:
        args = params.arguments
        item_name = args.get("item_name", "")
        quantity = args.get("quantity", 1)
        weight_variation = args.get("weight_variation", "")

        item_id = None
        variant_id = None
        
        # If user wants to add the last queried product
        if last_product_state.get("last_product") and last_product_state["last_product"]:
            item_name = last_product_state["last_product"]["name"]
            item_id = last_product_state["last_product"]["id"]
            logger.debug(f"Using last queried product: {item_name}")

            variations = last_product_state["last_product"].get("weightOptions", [])
            if variations:
                if weight_variation:
                    # Find matching variation
                    for variant in variations:
                        variant_weight = variant.get("weight", "").lower()
                        # Match various formats: "500g", "500 gram", "1kg", "1 kilo"
                        if weight_variation.lower() in variant_weight or variant_weight in weight_variation.lower():
                            variant_id = variant.get("id")
                            weight_variation = variant.get("weight")
                            break
                    
                    if not variant_id:
                        # If no match found, use first variation
                        variant_id = variations[0].get("id")
                        weight_variation = variations[0].get("weight")
                        logger.warning(f"Weight variation not found, using default: {weight_variation}")
                else:
                    # If no variation specified, use first available
                    variant_id = variations[0].get("id")
                    weight_variation = variations[0].get("weight")
                    logger.debug(f"No variation specified, using default: {weight_variation}")
            
            logger.debug(f"Using last queried product: {item_name} - Variation: {weight_variation}")
        else: 
            logger.debug("last product nhin tha")
            api_resp = fetch_product_details(item_name)
            if api_resp:
                logger.debug(f"Product details retrieved: {api_resp}")
                product_details = None
                for product in api_resp['botReplyJson']:
                    if product.get("id"):
                        product_details = product
                        break
                last_product_state["last_product"] = product_details
                item_name = product_details["name"]
                item_id = product_details["id"]
                variations = last_product_state["last_product"].get("weightOptions", [])
                if variations:
                    if weight_variation:
                        # Find matching variation
                        for variant in variations:
                            variant_weight = variant.get("weight", "").lower()
                            # Match various formats: "500g", "500 gram", "1kg", "1 kilo"
                            if weight_variation.lower() in variant_weight or variant_weight in weight_variation.lower():
                                variant_id = variant.get("id")
                                weight_variation = variant.get("weight")
                                break
                        
                        if not variant_id:
                            # If no match found, use first variation
                            variant_id = variations[0].get("id")
                            weight_variation = variations[0].get("weight")
                            logger.warning(f"Weight variation not found, using default: {weight_variation}")
                    else:
                        # If no variation specified, use first available
                        variant_id = variations[0].get("id")
                        weight_variation = variations[0].get("weight")
                        logger.debug(f"No variation specified, using default: {weight_variation}")
                
                logger.debug(f"Using last queried product: {item_name} - Variation: {weight_variation}")
            else:
                logger.error(f"Failed to fetch product details for {item_name}")
                await params.result_callback({
                    "error": f"Could not retrieve details for {item_name}",
                    "product_name": item_name
                })
                return
        
        if not item_name:
            logger.error("No item specified and no last product available")
            await params.result_callback({
                "status": "error",
                "message": "कृपया बताएं कि आप कौन सा प्रोडक्ट cart में add करना चाहते हैं। (Please specify which product you want to add to cart.)"
            })
            return
        
        logger.debug(f"Adding to cart: {item_name} - Quantity: {quantity}")
    

        if weight_variation:
            message = f"{quantity} {item_name} ({weight_variation}) आपके cart में add कर दिया गया है।"
        else:
            message = f"{quantity} {item_name} आपके cart में add कर दिया गया है।"
        
        frame = RTVIServerMessageFrame(
            data={
                "type": "addToCart",
                "payload": {
                    "quantity": quantity,
                    "productId": item_id,
                    "variationId": variant_id
                }
            }
        )
        await rtvi_processor.push_frame(frame)
        
        # Return success with cart details
        await params.result_callback({
            "status": "success",
            "message": message,
            "item_added": item_name,
            "quantity": quantity,
            "weight_variation": weight_variation
        })
        
    except Exception as e:
        logger.error(f"Error in add_to_cart_from_api: {str(e)}")